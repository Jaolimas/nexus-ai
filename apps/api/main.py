from apps.api.app import create_app
from backend.core.config import get_settings
from backend.core.logging import configure_logging

configure_logging()
app = create_app(get_settings())
