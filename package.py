"""Create the Kodi TV installer with Python 3 and ImageMagick."""
import hashlib
import shutil
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'plugin.video.rdsearch'
MANIFEST = SOURCE / 'addon.xml'
HERO = SOURCE / 'resources/skins/Default/media/rd-hero.png'


def publish_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.with_name(path.name + '.sha256').write_text(hashlib.sha256(data).hexdigest(), encoding='ascii')


def repository(plugin_zip):
    # Kodi expects <datadir>/<id>/<id>-<version>.zip for each catalog entry.
    feed = ROOT / 'repo'
    manifest = ROOT / 'repository.rdstream' / 'addon.xml'
    repo = ET.parse(manifest).getroot()
    installer = ROOT / ('{id}-{version}.zip'.format(**repo.attrib))
    if installer.name not in (ROOT / 'index.html').read_text(encoding='utf-8'):
        raise ValueError('Update the repository link to ' + installer.name)
    with ZipFile(installer, 'w') as archive:
        archive.writestr(ZipInfo(manifest.relative_to(ROOT).as_posix()), manifest.read_bytes(),
                         compress_type=ZIP_DEFLATED)
    catalog = ET.Element('addons')
    for package in (plugin_zip, installer):
        with ZipFile(package) as archive:
            addon = ET.fromstring(archive.read(archive.namelist()[0]))
            assert package.name == '{id}-{version}.zip'.format(**addon.attrib)
            catalog.append(addon)
        publish_file(feed / addon.get('id') / package.name, package.read_bytes())
    publish_file(feed / 'addons.xml', ET.tostring(catalog, encoding='utf-8', xml_declaration=True))


def package():
    info = ET.parse(MANIFEST).getroot()
    assert info.attrib['id'] == SOURCE.name
    dest = ROOT / (SOURCE.name + '-' + info.attrib['version'] + '.zip')
    if dest.name not in (ROOT / 'index.html').read_text(encoding='utf-8'):
        raise ValueError('Update the File Manager link to ' + dest.name)
    convert = shutil.which('magick') or shutil.which('convert')
    if not convert:
        raise RuntimeError('Install ImageMagick to encode the background')
    background = subprocess.check_output([convert, str(HERO), '-strip', '-quality', '76', 'jpg:-'])
    # Write a fresh, single-root ZIP. Keep the manifest first and the largest file last.
    paths = sorted(p for p in SOURCE.rglob('*') if p.is_file() and p not in (MANIFEST, HERO)
                   and p.suffix in ('.xml', '.png', '.py', '.json', '.md') and not p.is_symlink())
    with ZipFile(dest, 'w', compression=ZIP_DEFLATED, allowZip64=False) as archive:
        for path in [MANIFEST] + paths + [HERO]:
            name = path.relative_to(ROOT).as_posix()
            if path == HERO:
                name, data = name[:-3] + 'jpg', background
            else:
                data = path.read_bytes()
                if path.suffix == '.xml':
                    data = data.replace(b'rd-hero.png', b'rd-hero.jpg')
                    ET.fromstring(data)
            entry = ZipInfo(name)
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(dest) as archive:
        assert archive.testzip() is None
        assert archive.namelist()[0] == SOURCE.name + '/addon.xml'
        assert all(n.startswith(SOURCE.name + '/') for n in archive.namelist())
    shutil.copyfile(dest, ROOT / 'rd-kodi.zip')
    repository(dest)
    print(dest.name, dest.stat().st_size, 'bytes')


if __name__ == '__main__':
    package()
