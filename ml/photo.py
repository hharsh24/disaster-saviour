"""Opens an uploaded photo safely and reads its GPS position, if it has one."""
import io
import math

from PIL import ExifTags, Image, ImageOps

ALLOWED_TYPES = ('JPEG', 'PNG', 'WEBP')     # JPEG also opens MPO, a JPEG that some phones and drones make
# Longest side of the copy we check and keep, in pixels. YOLO shrinks photos to 640 anyway.
LONGEST_SIDE = 1600


def open_photo(photo_bytes):
    """Return (image, gps). gps is (lat, long) or None. Raises ValueError if it is not a photo.

    The image is a smaller copy: fast to open on a phone, and without hidden data.
    """
    try:
        original = Image.open(io.BytesIO(photo_bytes), formats=ALLOWED_TYPES)
        gps = read_gps(original)
        # Phones save some photos sideways with a note to turn them. Turn them now.
        image = ImageOps.exif_transpose(original).convert('RGB')
        image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))       # never makes a photo bigger
        return image, gps
    except Exception as error:
        raise ValueError('not a photo we can read') from error


def read_gps(image):
    """(lat, long) from the photo file, or None."""
    try:
        gps = image.getexif().get_ifd(ExifTags.IFD.GPSInfo)
        lat = _degrees(gps[ExifTags.GPS.GPSLatitude], gps[ExifTags.GPS.GPSLatitudeRef], 'S')
        long = _degrees(gps[ExifTags.GPS.GPSLongitude], gps[ExifTags.GPS.GPSLongitudeRef], 'W')
    except Exception:
        return None     # no GPS in this photo, or it is damaged
    # Cameras write 0, 0 when they have no GPS signal. That point is in the sea.
    if (lat, long) == (0, 0) or not is_real_place(lat, long):
        return None
    return lat, long


def _degrees(parts, direction, negative_direction):
    degrees, minutes, seconds = (float(part) for part in parts)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if direction.strip('\x00 ').upper() == negative_direction else value


def is_real_place(lat, long):
    return (lat is not None and long is not None
            and math.isfinite(lat) and math.isfinite(long)
            and -90 <= lat <= 90 and -180 <= long <= 180)
