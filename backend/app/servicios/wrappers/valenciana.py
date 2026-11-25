from . import crear_app
from .lectores import leer_valenciana

app = crear_app("valenciana", "Wrapper_CV", "CSV", leer_valenciana, coordenadas=False)
