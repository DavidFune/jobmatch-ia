import base64

def decoder_text(text_encode: str):
    decoded_bytes = base64.b64decode(text_encode)
    original_text = decoded_bytes.decode('utf-8')
    return original_text