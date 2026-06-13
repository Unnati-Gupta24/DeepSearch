import re

def clean_text(text: str) -> str:
    """
    Clean scraped text for AI summarization:
    - Removes blank lines and excessive whitespace
    - Keeps paragraph structure
    - Removes non-printable characters
    """
    if not text:
        return ""

    # Normalize spaces within each line
    paragraphs = [re.sub(r'\s+', ' ', p.strip()) for p in text.splitlines() if p.strip()]

    # Join cleaned paragraphs with a single newline
    cleaned = '\n'.join(paragraphs)

    # Remove stray non-printable chars
    cleaned = ''.join(ch for ch in cleaned if ch.isprintable())

    return cleaned

def remove_boilerplate(text: str) -> str:
    noise_words = ["login", "signup", "subscribe", "comments", "share", "faq", "contact"]
    pattern = re.compile(r'\b(?:' + '|'.join(noise_words) + r')\b', re.IGNORECASE)
    return pattern.sub('', text)


def clean_content(text: str) -> str:
    text = clean_text(text)
    text = remove_boilerplate(text)
    return text