import time
import pyotp


def generate_totp_secret() -> str:
    """
    Generate a random Base32 encoded secret key using pyotp.
    """
    return pyotp.random_base32()


def get_totp_instance(
    secret: str,
    interval: int = 30,
    digits: int = 6,
) -> pyotp.TOTP:
    """
    Create a pyotp.TOTP instance for the given secret.
    """
    clean_secret = secret.strip().replace(' ', '').replace('-', '').upper()
    return pyotp.TOTP(s=clean_secret, interval=interval, digits=digits)


def get_totp_token(
    secret: str,
    timestamp: float | None = None,
    interval: int = 30,
    digits: int = 6,
) -> str:
    """
    Compute current TOTP token using pyotp.
    """
    totp = get_totp_instance(secret, interval=interval, digits=digits)
    if timestamp is not None:
        return totp.at(int(timestamp))
    return totp.now()


def verify_totp_token(
    secret: str,
    token: str | int,
    window: int = 1,
    interval: int = 30,
    timestamp: float | None = None,
    digits: int = 6,
) -> tuple[bool, int | None]:
    """
    Verify a TOTP token against a secret using pyotp.
    Allows for clock skew of `window` intervals before and after.
    Returns (True, matched_step) or (False, None).
    """
    if token is None:
        return False, None

    token_str = str(token).strip().replace(' ', '')
    if len(token_str) != digits or not token_str.isdigit():
        return False, None

    totp = get_totp_instance(secret, interval=interval, digits=digits)
    for_time = int(timestamp) if timestamp is not None else None

    # pyotp.verify checks +/- valid_window steps
    is_valid = totp.verify(token_str, for_time=for_time, valid_window=window)
    if not is_valid:
        return False, None

    # Determine matched step for replay protection
    ref_time = for_time if for_time is not None else int(time.time())
    current_step = ref_time // interval
    for offset in range(-window, window + 1):
        step = current_step + offset
        if totp.at(step * interval) == token_str:
            return True, step

    return True, current_step


def build_otpauth_uri(
    secret: str,
    account_name: str,
    issuer: str = 'UniMarket',
    digits: int = 6,
    interval: int = 30,
) -> str:
    """
    Generate an otpauth:// URI using pyotp's provisioning_uri.
    """
    totp = get_totp_instance(secret, interval=interval, digits=digits)
    return totp.provisioning_uri(name=account_name, issuer_name=issuer)
