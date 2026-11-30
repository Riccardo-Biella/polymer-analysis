# Project documentation

This folder describes the current `poly_package` implementation.
The documents use the terms in [nomenclature.md](nomenclature.md).
The writing reference is [ASD-STE100](https://www.asd-ste100.org/about_STE.html).
Python identifiers and project terms are technical names.

| Document | Contents |
|---|---|
| [Basic data classes and project classes](basic_classes.md) | Project objects, sheet rows, curves, results, steps, reports, fits, and support classes. |
| [Runner function](runner.md) | Run arguments, target selection, parameter sources, plans, execution, and target outcomes. |
| [Fingerprint function](fingerprinting.md) | Fingerprint inputs, hash calculation, file hash cache, and change detection. |
| [Store and load](store_load.md) | YAML records, arrays files, save and load methods, versions, and trash. |
| [Nomenclature](nomenclature.md) | Definitions of project terms. |
| [Extension guide](extending.md) | Procedures for new plugins, steps, curve sets, results, models, and readers. |

The files in `archive/` describe earlier designs and changes.
The current source code defines the package behavior.
