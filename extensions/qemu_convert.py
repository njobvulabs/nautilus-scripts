import os
import shutil
import subprocess
from gi.repository import GObject, Nautilus

FORMATS = {
    '.qcow2': ('qcow2', 'QCow2 (KVM)'),
    '.vdi': ('vdi', 'VDI (VirtualBox)'),
    '.img': ('raw', 'IMG (Raw)'),
}

VALID_SOURCES = ('.qcow2', '.raw', '.img', '.vmdk', '.vdi', '.iso')


class QemuConvertExtension(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, files):
        if len(files) != 1 or files[0].is_directory():
            return ()

        file_path = files[0].get_location().get_path()
        if not file_path:
            return ()

        if not shutil.which('qemu-img'):
            return ()

        base, ext = os.path.splitext(file_path)
        ext = ext.lower()

        if ext not in VALID_SOURCES:
            return ()

        main_item = Nautilus.MenuItem(
            name='QemuConvert::Main',
            label='QEMU Convert',
            tip='Convert virtual disk image format'
        )
        main_menu = Nautilus.Menu()
        main_item.set_submenu(main_menu)

        for out_ext, (out_format, label) in FORMATS.items():
            if out_ext == ext:
                continue
            item = Nautilus.MenuItem(
                name=f'QemuConvert::To{out_format}',
                label=f'Convert to {label}',
                tip=f'Convert virtual disk to {label}'
            )
            item.connect(
                'activate', self._convert, file_path, out_format, base, out_ext
            )
            main_menu.append_item(item)

        return (main_item,)

    def _convert(self, menu, file_path, out_format, base, out_ext):
        subprocess.Popen(
            ['qemu-img', 'convert', '-O', out_format, file_path, f'{base}{out_ext}']
        )
