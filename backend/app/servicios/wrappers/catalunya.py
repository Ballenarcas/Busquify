from . import crear_app
from .lectores import leer_catalunya

app = crear_app("catalunya", "Wrapper_CAT", "XML", leer_catalunya, coordenadas=True)
