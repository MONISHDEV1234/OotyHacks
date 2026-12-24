"""The container files: the image shows the real API, and the processor-only build leaves out every CUDA package."""

import re
import subprocess

import yaml

from api.settings import ROOT

DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_the_image_has_the_pages_that_call_the_api():
    assert re.search(r"^RUN pnpm (run )?build:api$", DOCKERFILE, re.M)
    assert not re.search(r"^RUN pnpm build$", DOCKERFILE, re.M)


def test_processor_only_requirements(tmp_path):
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    (tmp_path / "requirements.lock").write_text(lock, encoding="utf-8")
    edit = re.search(r"sed -i (.*?) requirements\.lock;", DOCKERFILE, re.S).group(1).replace("\\\n", " ")
    subprocess.run(f"sed -i {edit} requirements.lock", shell=True, check=True, cwd=tmp_path)
    left = (tmp_path / "requirements.lock").read_text(encoding="utf-8")
    pins = [x for x in left.splitlines() if "==" in x and not x.startswith("#")]
    assert not [x for x in pins if re.match(r"(nvidia-.*-cu12|cuda-|triton)", x) or "cu128" in x]
    assert "whl/cpu" in left and any(x.startswith("torch==") and x.endswith("+cpu") for x in pins)
    assert "nvidia-ml-py" in left  # a small Python package that others ask for: not CUDA


def test_compose_downloads_the_models_before_the_app_starts():
    c = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))["services"]
    assert c["models"]["command"] == ["python", "backend/get_models.py"]
    assert c["app"]["depends_on"]["models"]["condition"] == "service_completed_successfully"
    assert c["app"]["environment"]["OOTY_MODELS"] == "real"
    assert c["app"]["ports"][0].startswith("127.0.0.1:")  # no login, so never open to the network
