"""The plugin folder.

Each module or package in this folder is a plugin. The package imports all plugins at start.
A plugin registers analysis steps, result types, curve sets, models and file readers.

The plugins ``rheology`` and ``dsc`` come with the package. Put your own plugins here
(one ``.py`` file or one package folder), or list them in ``plugins:`` of ``project.yaml``.
"""
