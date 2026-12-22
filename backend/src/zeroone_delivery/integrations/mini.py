import hashlib
import hmac
import json
import time
import urllib.parse


def validate_init_data(init_data_raw: str, bot_token: str, max_age_seconds: int = 300) -> dict:
    """
    Validates Telegram WebApp initData string using HMAC-SHA256 according to Telegram specifications:
    secret_key = HMAC_SHA256(b"WebAppData", bot_token)
    hash = HMAC_SHA256(secret_key, data_check_string).hex()
    """
    if not bot_token or not bot_token.strip():
        raise ValueError("Bot token is not configured")

    parsed = urllib.parse.parse_qsl(
        init_data_raw, keep_blank_values=True, strict_parsing=True, max_num_fields=32, errors="strict"
    )
    data_dict = dict(parsed)

    if len(parsed) != len(data_dict) or any(not k or "\n" in k + v or "=" in k for k, v in parsed):
        raise ValueError("Invalid parameters")
    hash_val = data_dict.pop("hash", None)
    if not hash_val or not isinstance(hash_val, str):
        raise ValueError("Missing hash parameter")

    auth_date = data_dict.get("auth_date")
    if not auth_date:
        raise ValueError("Missing auth_date parameter")

    try:
        auth_timestamp = int(auth_date)
    except (ValueError, TypeError):
        raise ValueError("Invalid auth_date format")

    if not 0 <= time.time() - auth_timestamp <= max_age_seconds:
        raise ValueError("Data expired")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(data_dict.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(hash_val, expected_hash):
        raise ValueError("Invalid signature")

    result = dict(data_dict)
    if "user" in result:
        try:
            parsed_user = json.loads(result["user"])
        except (ValueError, RecursionError):
            raise ValueError("Invalid user JSON payload")
        if not isinstance(parsed_user, dict):
            raise ValueError("Invalid user payload")
        result["user"] = parsed_user

    result["hash"] = hash_val
    return result
