from slowapi import Limiter
from slowapi.util import get_remote_address

# Limite por IP (independente da cota diária de IA, que é por conta).
limiter = Limiter(key_func=get_remote_address)
