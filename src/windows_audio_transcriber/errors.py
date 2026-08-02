"""Typed, user-safe failures for the M0 CLI."""


class PrototypeError(Exception):
    """Base class for expected errors that can be shown without a traceback."""


class ConfigurationError(PrototypeError):
    pass


class AudioDeviceError(PrototypeError):
    pass


class CaptureError(PrototypeError):
    pass


class DiskSpaceError(PrototypeError):
    pass


class ManifestError(PrototypeError):
    pass


class TranscriptionError(PrototypeError):
    pass


class GPUUnavailableError(TranscriptionError):
    pass


class ModelDownloadError(TranscriptionError):
    pass


class TranscriptionCancelled(TranscriptionError):
    pass
