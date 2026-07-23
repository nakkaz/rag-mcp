"""Genera el valor de WEB_PASSWORD_HASH. Uso: python hash_password.py <contraseña>"""
import sys

from web_demo.security import hash_password

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python hash_password.py <contraseña>")
        sys.exit(1)
    print(hash_password(sys.argv[1]))
