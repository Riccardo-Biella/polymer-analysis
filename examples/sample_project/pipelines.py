"""The two analyses of the sample project, as Python functions.

- ``run_main(proj)``: version "main", with the files of the project folder.
- ``run_v2(proj)``: version "v2". First copy the files of ``variants/v2/`` into the project folder.

Each function returns the ``RunReport`` of each ``proj.run`` call, in order.
Other keyword arguments (for example ``progress=None``) go to each ``proj.run`` call.

Example::

    import sys; sys.path.insert(0, r"<project folder>")
    from poly_package import Project
    import pipelines

    proj = Project(r"<project folder>")
    pipelines.run_main(proj)
    proj.status()
"""

from __future__ import annotations

#: The steps that have an average for each material, and the ``log`` value of the average.
AVERAGED = [("rheology.import_mc", True), ("rheology.crs", False), ("rheology.fit", False),
            ("rheology.vgp_plateau", False), ("rheology.crossover", False), ("dsc.tg", False)]


def _averages(proj, version, steps, **kw):
    return [proj.run(f"{step.split('.')[0]}.average", of=step, of_version=version, log=log,
                     version=version, **kw) for step, log in steps]


def run_main(proj, version: str = "main", **kw):
    """Run the full analysis: import, CRS, small analyses, fit, DSC and the averages."""
    v = {"version": version, **kw}
    reports = [
        proj.run("rheology.import_mc", **v),
        proj.run("rheology.import_raw", **v),
        proj.run("rheology.split_by_T", on={"raw": version}, **v),
        proj.run("rheology.crs", on={"mc": version}, **v),
        proj.run("rheology.vgp_plateau", on={"mc": version}, **v),
        proj.run("rheology.crossover", on={"mc": version}, **v),
        proj.run("rheology.fit", params="sample-maxwell-2", on={"mc": version, "crs": version}, **v),
        proj.run("dsc.import", params="sample-import", **v),
        proj.run("dsc.tg", params="sample-Tg", on={"dsc": version}, **v),
    ]
    return reports + _averages(proj, version, AVERAGED, **kw)


def run_v2(proj, version: str = "v2", **kw):
    """Run version v2 on the imports of version "main".

    The CRS uses the saved set ``v2-window`` and a smaller ``ns`` for one measurement.
    ``dsc.tg`` uses the same settings as "main", so its fingerprints are equal to "main".
    """
    v = {"version": version, **kw}
    on_mc = {"mc": "main"}
    reports = [
        proj.run("rheology.crs", params="v2-window", on=on_mc,
                 overrides={"WB100-Mw500-1": {"ns": 60}}, **v),
        proj.run("rheology.vgp_plateau", on=on_mc, **v),
        proj.run("rheology.crossover", on=on_mc, **v),
        proj.run("rheology.fit", params="sample-maxwell-2", on={"mc": "main", "crs": version}, **v),
        proj.run("dsc.tg", params="sample-Tg", on={"dsc": "main"}, **v),
    ]
    steps = [s for s in AVERAGED if s[0] != "rheology.import_mc"]
    return reports + _averages(proj, version, steps, **kw)
