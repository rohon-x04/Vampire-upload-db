"""Read RAR and 7z archives. Both return [(path, bytes)]."""
import io, os, tempfile
import py7zr, rarfile

class BadPassword(Exception):
    pass

def charge(budget, size):
    budget[0] -= size
    budget[1] -= 1
    if min(budget) < 0:
        raise ValueError("Archive is too large or has too many files")

def read_7z(data, passwords, budget):
    locked = False
    for pw in [None, *passwords]:
        left = list(budget)
        try:
            with py7zr.SevenZipFile(io.BytesIO(data), password=pw) as z:
                locked = locked or z.needs_password()
                if z.needs_password() and pw is None:
                    continue
                for f in z.list():  # check sizes before extracting
                    if not f.is_directory:
                        charge(left, f.uncompressed)
                with tempfile.TemporaryDirectory() as tmp:
                    z.extractall(tmp)
                    out = []
                    for root, _, names in os.walk(tmp):
                        for n in names:
                            path = os.path.join(root, n)
                            if not os.path.islink(path):
                                with open(path, "rb") as fh:
                                    out.append((os.path.relpath(path, tmp), fh.read()))
            budget[:] = left
            return out
        except py7zr.exceptions.PasswordRequired:
            locked = True
        except ValueError:
            raise
        except Exception:
            if not locked and pw is None:
                raise
    if locked:
        raise BadPassword
    raise ValueError("Cannot read 7z")

def read_rar(data, passwords, budget):
    with rarfile.RarFile(io.BytesIO(data)) as z:
        locked = z.needs_password()
        for pw in (passwords if locked else [None]):
            left = list(budget)
            try:
                if pw:
                    z.setpassword(pw)
                out = []
                for f in z.infolist():
                    if f.is_file():
                        charge(left, f.file_size)
                        out.append((f.filename, z.read(f)))
                if not out:
                    continue
                budget[:] = left
                return out
            except (ValueError, rarfile.RarCannotExec):
                raise
            except rarfile.Error:
                if not locked:
                    raise
    if locked:
        raise BadPassword
    return []
