from os import environ
from pathlib import Path

import dynamic_yaml
from dynamic_yaml.yaml_wrappers import YamlDict
from yaml import YAMLError

from . import core


CONFIG_NAME = 'env-config.yaml'
LOCAL_CONFIG_NAME = 'env-config.local.yaml'


def find_upwards(d: Path, filename: str):
    root = Path(d.root)

    while d != root:
        attempt = d / filename
        if attempt.exists():
            return attempt
        d = d.parent

    return None


def _load_local(local_fpath: Path) -> YamlDict | None:
    try:
        with local_fpath.open() as fo:
            loader = dynamic_yaml.DynamicYamlLoader(fo)
            try:
                node = loader.get_single_node()
                if node is None:
                    return None
                local = loader.construct_document(node)
            finally:
                loader.dispose()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, YAMLError) as e:
        raise core.UserError(f'Cannot load {local_fpath}: {e}') from e

    if not isinstance(local, YamlDict):
        raise core.UserError(f'{local_fpath} must contain a YAML mapping')
    return local


def _merge(base: YamlDict, local: YamlDict) -> YamlDict:
    # Reading through YamlDict would interpolate values before the files are combined.
    merged = base._collection.copy()
    for key, local_value in local._collection.items():
        base_value = merged.get(key)
        if isinstance(base_value, YamlDict) and isinstance(local_value, YamlDict):
            local_value = _merge(base_value, local_value)
        merged[key] = local_value
    return YamlDict(merged)


def load(start_at: Path):
    if start_at.is_dir():
        # Keep logical parents for symlinks unless the path traverses `..`.
        start_dpath = start_at.resolve() if '..' in start_at.parts else start_at.absolute()
        config_fpath = find_upwards(start_dpath, CONFIG_NAME)
    elif start_at.suffix == '.yaml':
        config_fpath = start_at
    else:
        raise core.UserError(f'{start_at} should be a directory or .yaml file')

    if config_fpath is None:
        raise core.UserError(f'No {CONFIG_NAME} in {start_at} or parents')

    with config_fpath.open() as fo:
        config = dynamic_yaml.load(fo)

    if config_fpath.name == CONFIG_NAME and (
        local := _load_local(config_fpath.with_name(LOCAL_CONFIG_NAME))
    ):
        config = _merge(config, local)
        config._set_as_root()

    config._collection['env'] = YamlDict(environ)
    config._collection.setdefault('group', {})
    config._collection.setdefault('profile', YamlDict())

    return config
