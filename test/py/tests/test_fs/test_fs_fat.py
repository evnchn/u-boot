# SPDX-License-Identifier:      GPL-2.0+
# Copyright (c) 2023 Weidmüller Interface GmbH & Co. KG
# Author: Christian Taedcke <christian.taedcke@weidmueller.com>
#
# U-Boot File System: FAT Test

"""
This test verifies fat specific file system behaviour.
"""

import os
import pytest
import re
from subprocess import check_call
from fstest_defs import ADDR
from fstest_helpers import assert_fs_integrity

@pytest.mark.boardspec('sandbox')
@pytest.mark.slow
class TestFsFat(object):
    def test_fs_fat1(self, ubman, fs_obj_fat):
        """Test that `fstypes` prints a result which includes `sandbox`."""
        fs_type,fs_img = fs_obj_fat
        with ubman.log.section('Test Case 1 - fatinfo'):
            # Test Case 1 - ls
            output = ubman.run_command_list([
                'host bind 0 %s' % fs_img,
                'fatinfo host 0:0'])
            assert(re.search('Filesystem: %s' % fs_type.upper(), ''.join(output)))

    @pytest.mark.parametrize('fs_type,clust_size,size_kb', [
        # the last sectors of the FAT12 volume do not fill a cluster
        ('fat12', 4, 1024), ('fat16', 4, 16384)])
    def test_fs_fat2(self, ubman, fs_type, clust_size, size_kb):
        """Test that writing to a full volume fails without doing damage"""
        fs_img = os.path.join(ubman.config.persistent_data_dir,
                              'full.%s.img' % fs_type)

        def write(name, size):
            output = ubman.run_command(
                'fatwrite host 0:0 %x %s %x' % (ADDR, name, size))
            return '%d bytes written' % size in output

        if os.path.exists(fs_img):
            os.remove(fs_img)
        check_call('mkfs.vfat -F %s -s %d -C %s %d' %
                   (fs_type[3:], clust_size, fs_img, size_kb), shell=True)
        with ubman.log.section('Test Case 2 - full volume'):
            ubman.run_command_list([
                'host bind 0 %s' % fs_img,
                'mw.b %x 5a 40000' % ADDR])
            assert(write('first', 0x40000))
            assert(write('keep', 0x1000))

            # Use up all free clusters
            count = 0
            size = 0x2000000
            while size:
                if write('fill%d' % count, size):
                    count += 1
                else:
                    size >>= 1
            assert_fs_integrity(fs_type, fs_img)

            # A new directory needs a cluster, too
            ubman.run_command('fatmkdir host 0:0 dir')
            assert_fs_integrity(fs_type, fs_img)

            # If a file cannot grow, its old contents must survive
            ubman.run_command('mw.b %x a5 20000' % ADDR)
            assert(not write('keep', 0x20000))
            output = ubman.run_command_list([
                'mw.b %x 5a 1000' % ADDR,
                'fatload host 0:0 %x keep' % (ADDR + 0x40000),
                'cmp.b %x %x 1000' % (ADDR, ADDR + 0x40000)])
            assert('Total of 4096 byte(s) were the same' in output[-1])
            assert_fs_integrity(fs_type, fs_img)

            # Free clusters in front of the file must be found
            ubman.run_command('fatrm host 0:0 first')
            assert(write('keep', 0x20000))
            assert_fs_integrity(fs_type, fs_img)
        os.remove(fs_img)
