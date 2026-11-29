import os
import tempfile
from pathlib import Path

_WORKDIR = Path(tempfile.mkdtemp(prefix="cross-check-tests-"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_WORKDIR / 'app.db'}")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/0")
os.environ.setdefault("JWT_SECRET", "test-secret-of-at-least-thirty-two-chars")
os.environ.setdefault("JWT_ISSUER", "yangfan-test")
os.environ.setdefault("ARTIFACTS_DIR", str(_WORKDIR / "artifacts"))
os.environ.setdefault("SEED_DEMO", "true")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

Path(os.environ["ARTIFACTS_DIR"]).mkdir(exist_ok=True)
