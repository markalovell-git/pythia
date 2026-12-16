import uvicorn
from PyQt6.QtCore import QThread, pyqtSignal

from app.common.config import BACKEND_HOST, BACKEND_PORT
from app.common.logging_config import get_logger

log = get_logger(__name__)


class BackendWorker(QThread):
    """Runs the FastAPI/uvicorn server in a background thread."""

    started_ok = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("BackendWorker")
        self.server = None
        # Set when init_db() fails, so the GUI can show why instead of a
        # generic "failed to start" after the health-check timeout.
        self.startup_error: str | None = None

    def run(self):
        log.debug("BackendWorker starting uvicorn")
        # Import the app object directly (not the "module:attr" string) so a
        # frozen PyInstaller build statically pulls in the backend package.
        from app.backend.main import app as fastapi_app
        from app.common.database import init_db
        try:
            init_db()
        except Exception as e:
            log.exception("Database initialisation failed")
            self.startup_error = str(e) or type(e).__name__
            return
        config = uvicorn.Config(
            fastapi_app,
            host=BACKEND_HOST,
            port=BACKEND_PORT,
            log_level="error",
        )
        self.server = uvicorn.Server(config)
        self.server.run()
        log.debug("BackendWorker uvicorn exited")

    def stop(self):
        log.debug("BackendWorker stopping")
        if self.server is not None:
            self.server.should_exit = True
        self.wait()
