from . import crear_app
from .lectores import leer_canarias

app = crear_app("canarias", "Wrapper_CAN", "JSON", leer_canarias, coordenadas=True)
