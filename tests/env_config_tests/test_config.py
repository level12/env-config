from contextlib import chdir
from pathlib import Path
from unittest import mock

import pytest

from env_config import config, core


configs = Path(__file__).parent / 'configs'


def load(fname):
    with configs.joinpath(fname).open() as fo:
        config.load(fo)


class TestConfig:
    @mock.patch.dict(config.environ, {'DB_PASS': '123'})
    def test_vars_and_env(self):
        conf = config.load(configs / 'vars-and-env.yaml')
        # As dict
        assert conf['profile']['bar']['BAZ1'] == 'b1'

        # Like LazyDict
        assert conf.profile.bar.BAZ1 == 'b1'
        assert conf.profile.bar.BAZ2 == 'b2'

        # Interpolation
        assert conf.profile.aws.key == 'private/key'
        assert conf.profile.aws.secret == 'private/secret'

        # From environment
        assert conf.profile.db.password == '123/456'

    def test_no_config(self):
        with pytest.raises(core.UserError) as info:
            config.load(Path('/tmp'))

        assert str(info.value) == 'No env-config.yaml in /tmp or parents'

    def test_invalid_suffix(self):
        with pytest.raises(core.UserError) as info:
            config.load(Path('/tmp/fake.py'))

        assert str(info.value) == '/tmp/fake.py should be a directory or .yaml file'


class TestLocalConfig:
    @pytest.fixture
    def base_fpath(self, tmp_path):
        base_fpath = tmp_path / 'env-config.yaml'
        base_fpath.write_text(
            """\
var:
  api_host: https://dev.example.com
  jobs_path: /jobs
profile:
  dev: &dev
    API_URL: '{var.api_host}/v1'
    LOG_LEVEL: info
  tools: *dev
group:
  stack: [dev, tools]
  optional: [tools]
""",
        )
        return base_fpath

    def test_merge_before_interpolation(self, base_fpath):
        base_fpath.with_name('env-config.local.yaml').write_text(
            """\
var:
  api_host: http://localhost:8000
profile:
  dev:
    LOG_LEVEL: debug
  worker:
    WORKER_URL: '{var.api_host}{var.jobs_path}'
group:
  stack: [worker, dev]
  optional: []
""",
        )

        conf = config.load(base_fpath)

        assert dict(conf.profile.dev) == {
            'API_URL': 'http://localhost:8000/v1',
            'LOG_LEVEL': 'debug',
        }
        assert conf.profile.tools.LOG_LEVEL == 'info'
        assert conf.profile.worker.WORKER_URL == 'http://localhost:8000/jobs'
        assert list(conf.group.stack) == ['worker', 'dev']
        assert list(conf.group.optional) == []

    def test_uses_local_file_next_to_nearest_base(self, base_fpath):
        base_fpath.with_name('env-config.local.yaml').write_text('[ignored]')
        project_dpath = base_fpath.parent / 'project'
        child_dpath = project_dpath / 'child'
        child_dpath.mkdir(parents=True)
        (project_dpath / 'env-config.yaml').write_text(base_fpath.read_text())
        (project_dpath / 'env-config.local.yaml').write_text('profile: {dev: {LOG_LEVEL: debug}}')
        (child_dpath / 'env-config.local.yaml').write_text('[ignored]')

        conf = config.load(child_dpath)

        assert conf.profile.dev.LOG_LEVEL == 'debug'

    def test_relative_directory_search(self, base_fpath):
        child_dpath = base_fpath.parent / 'parent' / 'child'
        child_dpath.mkdir(parents=True)
        (child_dpath / 'env-config.yaml').write_text(base_fpath.read_text())
        (child_dpath / 'env-config.local.yaml').write_text('profile: {dev: {LOG_LEVEL: debug}}')

        with chdir(child_dpath):
            assert config.load(Path()).profile.dev.LOG_LEVEL == 'debug'
            assert config.load(Path('..')).profile.dev.LOG_LEVEL == 'info'

    def test_symlink_directory_search(self, base_fpath):
        real_dpath = base_fpath.parent / 'shared' / 'app'
        real_dpath.mkdir(parents=True)
        (real_dpath.parent / 'env-config.yaml').write_text(base_fpath.read_text())
        (real_dpath.parent / 'env-config.local.yaml').write_text(
            'profile: {dev: {LOG_LEVEL: debug}}',
        )
        link_dpath = base_fpath.parent / 'app'
        link_dpath.symlink_to(real_dpath, target_is_directory=True)

        assert config.load(link_dpath).profile.dev.LOG_LEVEL == 'info'
        assert config.load(link_dpath / '..').profile.dev.LOG_LEVEL == 'debug'

    def test_custom_file_is_standalone(self, base_fpath):
        base_fpath.with_name('env-config.local.yaml').write_text('[ignored]')
        custom_fpath = base_fpath.with_name('ci.yaml')
        custom_fpath.write_text(base_fpath.read_text())

        conf = config.load(custom_fpath)

        assert conf.profile.dev.LOG_LEVEL == 'info'

    @pytest.mark.parametrize('contents', [None, '', '# local overrides\n', '{}'])
    def test_local_file_is_optional(self, base_fpath, contents):
        if contents is not None:
            base_fpath.with_name('env-config.local.yaml').write_text(contents)

        conf = config.load(base_fpath)

        assert conf.profile.dev.LOG_LEVEL == 'info'

    @pytest.mark.parametrize(
        ('contents', 'error'),
        [
            ('profile: [', 'Cannot load'),
            ('[dev]', 'must contain a YAML mapping'),
            ('null', 'must contain a YAML mapping'),
        ],
    )
    def test_invalid_local_file_names_path(self, base_fpath, contents, error):
        local_fpath = base_fpath.with_name('env-config.local.yaml')
        local_fpath.write_text(contents)

        with pytest.raises(core.UserError) as info:
            config.load(base_fpath)

        assert str(local_fpath) in str(info.value)
        assert error in str(info.value)

    def test_unreadable_local_file_names_path(self, base_fpath):
        local_fpath = base_fpath.with_name('env-config.local.yaml')
        local_fpath.mkdir()

        with pytest.raises(core.UserError) as info:
            config.load(base_fpath)

        assert str(local_fpath) in str(info.value)
