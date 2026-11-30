"""poly_package: analysis of polymer measurements.

Start with::

    from poly_package import Project, analysis_steps
    proj = Project("path/to/project")
    proj.check()
    analysis_steps.list()
"""

__version__ = "0.1.0"

from .core import analysis_steps  # noqa: E402
from .core.project import Project  # noqa: E402

__all__ = ["Project", "analysis_steps", "__version__"]
