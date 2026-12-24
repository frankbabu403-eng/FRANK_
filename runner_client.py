import httpx
from config import RUNNER_API_URL, RUNNER_API_TOKEN

class RunnerError(RuntimeError): pass

class RunnerClient:
    def _ready(self):
        if not RUNNER_API_URL or not RUNNER_API_TOKEN:
            raise RunnerError("Execution Runner configured nahi hai. Render par bot/dashboard chal sakte hain; Python projects chalane ke liye RUNNER_API_URL aur RUNNER_API_TOKEN set karein.")
    def _request(self, method, path, **kwargs):
        self._ready()
        headers=kwargs.pop("headers",{})
        headers["Authorization"]=f"Bearer {RUNNER_API_TOKEN}"
        try:
            r=httpx.request(method, RUNNER_API_URL+path, headers=headers, timeout=120, **kwargs)
            r.raise_for_status()
            return r.json() if r.content else {}
        except httpx.HTTPError as e:
            raise RunnerError(f"Runner connection failed: {e}") from e
    def upload(self, uid, pid, archive_path, name, main):
        with open(archive_path,"rb") as f:
            return self._request("POST","/v1/projects/upload",data={"user_id":str(uid),"project_id":pid,"name":name,"main_file":main},files={"file":(name,f,"application/zip")})
    def action(self, method, uid, pid, env=None):
        return self._request("POST",f"/v1/projects/{pid}/{method}",
                             json={"user_id":uid, "env": env or {}})
    def status(self,uid,pid):
        return self._request("GET",f"/v1/projects/{pid}/status",params={"user_id":uid})
    def logs(self,uid,pid):
        return self._request("GET",f"/v1/projects/{pid}/logs",params={"user_id":uid})
    def delete(self,uid,pid):
        return self._request("DELETE",f"/v1/projects/{pid}",params={"user_id":uid})
