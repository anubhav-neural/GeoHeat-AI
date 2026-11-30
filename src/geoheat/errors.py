"""Errors presented to callers and CLI users."""


class GeoHeatError(Exception):
    """Base class for expected workflow failures."""


class ConfigurationError(GeoHeatError):
    """A configuration could not be loaded or validated."""


class EarthEngineError(GeoHeatError):
    """Earth Engine initialization or authentication failed."""


class ScientificValidationError(GeoHeatError):
    """Research inputs or outputs violate a scientific safeguard."""
