"""
Configure the local Jenkins controller for the Smart College Timetable Generator.

Idempotent - safe to re-run. Reads credentials from .secrets/jenkins.env:
    JENKINS_URL=http://localhost:8080
    JENKINS_USER=<your jenkins user id>
    JENKINS_TOKEN=<API token from  <user> > Security > API Token>

What it does
  1. Installs the plugins the pipeline needs (and restarts Jenkins if required).
  2. Stores the kind cluster kubeconfig as Secret-file credential "kubeconfig-timetable".
  3. Sets global env var TIMETABLE_SOURCE_DIR (used while the job has no Git/GitHub SCM).
  4. Creates/updates Pipeline job "timetable-generator-cicd" from ./Jenkinsfile.
  5. Optionally triggers a build and streams the console log  (--build).

Usage:  python jenkins/configure_jenkins.py [--build] [--skip-plugins]
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

CONSOLE_NOTE = re.compile(r"\x1b\[8mha:.*?\x1b\[0m", re.S)   # Jenkins hidden console annotations
ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / ".secrets"
JOB_NAME = "timetable-generator-cicd"
CRED_ID = "kubeconfig-timetable"

PLUGINS = [
    "workflow-aggregator",      # Pipeline (declarative + Jenkinsfile)
    "pipeline-stage-view",      # stage view on the job page
    "pipeline-graph-view",      # modern pipeline graph / console
    "junit",                    # test result publishing + trend chart
    "credentials-binding",      # withCredentials([file(...)])
    "plain-credentials",        # Secret file credential type
    "timestamper",              # timestamps() option
    "git",                      # ready for the later GitHub step
    "github",
]


# --------------------------------------------------------------------------- HTTP
class Jenkins:
    def __init__(self, url: str, user: str, token: str) -> None:
        self.url = url.rstrip("/")
        self.auth = "Basic " + base64.b64encode(f"{user}:{token}".encode()).decode()

    def request(self, path: str, data: bytes | None = None, ctype: str | None = None,
                method: str | None = None, timeout: int = 60) -> tuple[int, bytes, dict]:
        req = urllib.request.Request(self.url + path, data=data, method=method)
        req.add_header("Authorization", self.auth)
        if ctype:
            req.add_header("Content-Type", ctype)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def json(self, path: str):
        status, body, _ = self.request(path)
        if status != 200:
            raise RuntimeError(f"GET {path} -> {status}: {body[:300]!r}")
        return json.loads(body)

    def groovy(self, script: str) -> str:
        data = urllib.parse.urlencode({"script": script}).encode()
        status, body, _ = self.request("/scriptText", data, "application/x-www-form-urlencoded")
        if status != 200:
            raise RuntimeError(f"script console -> {status}: {body[:500]!r}")
        return body.decode("utf-8", "replace").strip()

    def wait_until_up(self, timeout: int = 300) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                status, _, _ = self.request("/api/json", timeout=10)
                if status == 200:
                    return
            except Exception:
                pass
            time.sleep(5)
        raise RuntimeError("Jenkins did not come back up in time")


def load_env() -> dict:
    env_file = SECRETS / "jenkins.env"
    cfg = dict(line.split("=", 1) for line in env_file.read_text().splitlines() if "=" in line)
    missing = [k for k in ("JENKINS_URL", "JENKINS_USER", "JENKINS_TOKEN") if not cfg.get(k, "").strip()]
    if missing:
        sys.exit(f"Fill in {', '.join(missing)} in {env_file}")
    return {k: v.strip() for k, v in cfg.items()}


def groovy_str(value: str) -> str:
    """Encode an arbitrary string as a safe Groovy literal (via base64)."""
    return f"new String('{base64.b64encode(value.encode()).decode()}'.decodeBase64(), 'UTF-8')"


# --------------------------------------------------------------------------- steps
def install_plugins(j: Jenkins) -> None:
    installed = {p["shortName"] for p in j.json("/pluginManager/api/json?depth=1&tree=plugins[shortName,active]")["plugins"]}
    todo = [p for p in PLUGINS if p not in installed]
    if not todo:
        print("[skip] plugins already installed")
        return
    print("[..] installing plugins:", ", ".join(todo))
    xml = "<jenkins>" + "".join(f'<install plugin="{p}@latest" />' for p in todo) + "</jenkins>"
    status, body, _ = j.request("/pluginManager/installNecessaryPlugins", xml.encode(), "text/xml")
    if status not in (200, 302):
        raise RuntimeError(f"plugin install request -> {status}: {body[:300]!r}")
    deadline = time.time() + 900
    while time.time() < deadline:
        jobs = j.json("/updateCenter/api/json?depth=2&tree=jobs[name,status[type,success]]")["jobs"]
        pending = [x for x in jobs if x.get("status", {}).get("type") in ("Pending", "Installing")]
        failed = [x for x in jobs if x.get("status", {}).get("type") == "Failure"]
        if failed:
            raise RuntimeError(f"plugin install failures: {failed}")
        if not pending:
            break
        time.sleep(5)
    restart = j.groovy("println(jenkins.model.Jenkins.get().updateCenter.isRestartRequiredForCompletion())")
    if restart == "true":
        print("[..] restarting Jenkins to activate plugins")
        j.request("/safeRestart", b"", method="POST")
        time.sleep(15)
        j.wait_until_up()
    print("[ok] plugins installed")


def upsert_kubeconfig_credential(j: Jenkins) -> None:
    kubeconfig = (SECRETS / "kubeconfig-timetable.yaml").read_text()
    script = f"""
import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import com.cloudbees.plugins.credentials.domains.Domain
import org.jenkinsci.plugins.plaincredentials.impl.FileCredentialsImpl
import com.cloudbees.plugins.credentials.SecretBytes

def content = {groovy_str(kubeconfig)}
def cred = new FileCredentialsImpl(CredentialsScope.GLOBAL, '{CRED_ID}',
        'kubeconfig for local kind cluster "timetable"', 'kubeconfig-timetable.yaml',
        SecretBytes.fromBytes(content.getBytes('UTF-8')))
def store = SystemCredentialsProvider.getInstance().getStore()
def existing = store.getCredentials(Domain.global()).find {{ it.id == '{CRED_ID}' }}
if (existing) {{ store.updateCredentials(Domain.global(), existing, cred); println 'updated' }}
else {{ store.addCredentials(Domain.global(), cred); println 'created' }}
"""
    print(f"[ok] credential {CRED_ID}:", j.groovy(script))


def set_global_env(j: Jenkins) -> None:
    script = f"""
import hudson.slaves.EnvironmentVariablesNodeProperty
def jenkins = jenkins.model.Jenkins.get()
def props = jenkins.globalNodeProperties
def envProp = props.get(EnvironmentVariablesNodeProperty)
if (envProp == null) {{ envProp = new EnvironmentVariablesNodeProperty(); props.add(envProp) }}
envProp.envVars.put('TIMETABLE_SOURCE_DIR', {groovy_str(str(ROOT))})
jenkins.save()
println envProp.envVars['TIMETABLE_SOURCE_DIR']
"""
    print("[ok] TIMETABLE_SOURCE_DIR =", j.groovy(script))


def job_config_xml() -> str:
    jenkinsfile = (ROOT / "Jenkinsfile").read_text(encoding="utf-8")
    description = (
        "CI/CD for the Smart College Timetable Generator: tests in Docker (JUnit), versioned image "
        "pushed to localhost:5001, rolling deploy to the kind Kubernetes cluster, smoke test. "
        "App: http://localhost:30501. Definition synced from the project Jenkinsfile by "
        "jenkins/configure_jenkins.py (switch to 'Pipeline script from SCM' once GitHub is set up)."
    )
    return f"""<?xml version='1.1' encoding='UTF-8'?>
<flow-definition plugin="workflow-job">
  <description>{escape(description)}</description>
  <keepDependencies>false</keepDependencies>
  <properties>
    <org.jenkinsci.plugins.workflow.job.properties.DisableConcurrentBuildsJobProperty/>
  </properties>
  <definition class="org.jenkinsci.plugins.workflow.cps.CpsFlowDefinition" plugin="workflow-cps">
    <script>{escape(jenkinsfile)}</script>
    <sandbox>true</sandbox>
  </definition>
  <triggers/>
  <disabled>false</disabled>
</flow-definition>
"""


def upsert_job(j: Jenkins) -> None:
    xml = job_config_xml().encode("utf-8")
    status, _, _ = j.request(f"/job/{JOB_NAME}/api/json")
    if status == 200:
        status, body, _ = j.request(f"/job/{JOB_NAME}/config.xml", xml, "application/xml")
        action = "updated"
    else:
        status, body, _ = j.request(f"/createItem?name={JOB_NAME}", xml, "application/xml")
        action = "created"
    if status not in (200, 201):
        raise RuntimeError(f"job {action} -> {status}: {body[:500]!r}")
    print(f"[ok] job {JOB_NAME} {action}: {j.url}/job/{JOB_NAME}/")


def trigger_and_follow(j: Jenkins) -> int:
    next_no = j.json(f"/job/{JOB_NAME}/api/json?tree=nextBuildNumber")["nextBuildNumber"]
    status, body, _ = j.request(f"/job/{JOB_NAME}/buildWithParameters?DEPLOY=true", b"", method="POST")
    if status not in (200, 201):
        # first run of a parameterised declarative job: parameters are not registered yet
        status, body, _ = j.request(f"/job/{JOB_NAME}/build", b"", method="POST")
    if status not in (200, 201):
        raise RuntimeError(f"trigger -> {status}: {body[:300]!r}")
    print(f"[..] build #{next_no} queued: {j.url}/job/{JOB_NAME}/{next_no}/")
    start = 0
    while True:
        status, body, headers = j.request(f"/job/{JOB_NAME}/{next_no}/logText/progressiveText?start={start}")
        if status == 404:
            time.sleep(3)
            continue
        text = CONSOLE_NOTE.sub("", body.decode("utf-8", "replace"))
        sys.stdout.write(text.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"))
        sys.stdout.flush()
        start = int(headers.get("X-Text-Size", start))
        if headers.get("X-More-Data") != "true":
            break
        time.sleep(2)
    result = j.json(f"/job/{JOB_NAME}/{next_no}/api/json?tree=result")["result"]
    print(f"\n[{'ok' if result == 'SUCCESS' else '!!'}] build #{next_no}: {result}")
    return 0 if result == "SUCCESS" else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="trigger a build and stream its log")
    ap.add_argument("--skip-plugins", action="store_true")
    ap.add_argument("--build-only", action="store_true", help="only sync the job and build")
    args = ap.parse_args()

    cfg = load_env()
    j = Jenkins(cfg["JENKINS_URL"], cfg["JENKINS_USER"], cfg["JENKINS_TOKEN"])
    who = j.json("/whoAmI/api/json")
    if who.get("anonymous"):
        sys.exit("Authentication failed - check JENKINS_USER / JENKINS_TOKEN")
    print(f"[ok] authenticated to {j.url} as {who['name']}")

    if not args.build_only:
        if not args.skip_plugins:
            install_plugins(j)
        upsert_kubeconfig_credential(j)
        set_global_env(j)
    upsert_job(j)
    if args.build or args.build_only:
        return trigger_and_follow(j)
    return 0


if __name__ == "__main__":
    sys.exit(main())
