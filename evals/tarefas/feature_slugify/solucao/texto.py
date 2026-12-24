import re
import unicodedata


def slugify(texto, max_len=50):
    sem = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", "-", sem.lower()).strip("-")
    return s[:max_len].rstrip("-")
