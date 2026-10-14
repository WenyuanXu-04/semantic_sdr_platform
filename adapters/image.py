"""@req REQ-05 @req REQ-06 @req REQ-07 @req REQ-08 @req REQ-38"""

from io import BytesIO
import os
from pathlib import Path
import tempfile

from PIL import Image, UnidentifiedImageError

from link.protocol import TransferError


SUPPORTED_BUSINESSES = ("image",)


def load_business(business, path, maximum):
    if business not in SUPPORTED_BUSINESSES:
        raise TransferError("UNSUPPORTED_BUSINESS", f"Business is not implemented: {business}")
    return read_image(path, maximum)


def deliver_business(business, data, path, cancelled=None):
    if business not in SUPPORTED_BUSINESSES:
        raise TransferError("UNSUPPORTED_BUSINESS", f"Business is not implemented: {business}")
    return save_image(data, path, cancelled)


def describe_image(data):
    try:
        with Image.open(BytesIO(data)) as image:
            info = {"business": "image", "format": image.format,
                    "width": image.width, "height": image.height}
            image.verify()
        # verify() does not fully decode every image format; force pixel decoding.
        with Image.open(BytesIO(data)) as image:
            image.load()
        return info
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError,
            Image.DecompressionBombError) as error:
        raise TransferError("INVALID_PAYLOAD", f"Not a readable image: {error}") from error


def read_image(path, maximum):
    source = Path(path)
    try:
        if not source.is_file() or not 0 < source.stat().st_size <= maximum:
            raise TransferError("INVALID_INPUT", "Image missing, empty, or exceeds capacity")
        with source.open("rb") as stream:
            data = stream.read(maximum + 1)
    except OSError as error:
        raise TransferError("INVALID_INPUT", str(error)) from error
    if not 0 < len(data) <= maximum:
        raise TransferError("INVALID_INPUT", "Image size changed or exceeds capacity")
    try:
        info = describe_image(data)
    except TransferError as error:
        raise TransferError("INVALID_INPUT", str(error)) from error
    return data, info


def prepare_output(input_path, output_path):
    source, destination = Path(input_path).resolve(), Path(output_path).resolve()
    if source == destination or (destination.exists() and os.path.samefile(source, destination)):
        raise TransferError("OUTPUT_UNAVAILABLE", "Input and output must be different files")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists() and not destination.is_file():
            raise OSError("Output is not a regular file")
        # Probe without replacing the destination before accepting a session.
        with tempfile.TemporaryFile(dir=destination.parent):
            pass
    except OSError as error:
        raise TransferError("OUTPUT_UNAVAILABLE", str(error)) from error


def save_image(data, path, cancelled=None):
    info = describe_image(data)
    destination = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=destination.name + ".",
                                         suffix=".part", delete=False) as stream:
            temporary = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if cancelled is not None and cancelled.is_set():
            raise TransferError("PROCESSING_ABORTED", "Image delivery cancelled")
        os.replace(temporary, destination)
        temporary = None
    except OSError as error:
        raise TransferError("OUTPUT_UNAVAILABLE", str(error)) from error
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)
    return info
