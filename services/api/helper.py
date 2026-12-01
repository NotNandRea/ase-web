import re
import unicodedata

def name_prefix(user: User) -> str:
    """Start of the submission ZIP name, Name_LastName_StudentId_, with only the characters the backend accepts"""
    prefix = f"{user.name}_{user.last_name}_{user.student_id}_"
    # Remove the accents: NFKD splits ò into o + accent, then the accent is dropped because it is not ASCII
    decomposed = unicodedata.normalize("NFKD", prefix)
    ascii_only = decomposed.encode("ascii", "ignore").decode()
    # Every other character the backend refuses (spaces, apostrophes...) becomes _
    return re.sub(r"[^A-Za-z0-9._-]+", "_", ascii_only)