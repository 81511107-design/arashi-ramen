"""桌號專屬 QR Code 產生服務."""

from io import BytesIO
import qrcode


def generate_table_qr_png(target_url: str, box_size: int = 10, border: int = 3) -> bytes:
    """回傳高解析度 PNG 位元組（供下載與桌貼列印）."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(target_url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#1E1B18", back_color="#FFFFFF")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
