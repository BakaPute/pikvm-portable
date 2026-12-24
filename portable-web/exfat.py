"""Création d'un volume exFAT (mkfs.exfat n'est pas livré avec PiKVM)."""
import base64
import os
import struct
import zlib

SECTOR = 512
UPCASE = zlib.decompress(base64.b64decode(
    'eNqt2HXQFseWBvCe7hlc3uDWb5+GF280uLsHCxAcgoUQIIQQQgjB3d3d3Z0P+HB3d0IIIQR3P/uQ3dqqe9mquza/6j+emjoz3dPVY0J4QgolfB'
    'GIGCKmiCViizgirogn4osEIqEIiU9EIpFYJBFJRTKRXKQQKUUqkVqkEVqEhREkrEgr0omISC8yiIwik8gssoiswolsIrvIIXKKXCK3+FTkEXlF'
    'PpFfFBAFRSFRWBQRRUUxUVyUECVFKVFalBFlRTlRXlQQFUUlUVlUEZ+JqqKaqC5qiJric1FL1BZ1xBeirqgn6osGoqFoJBqLJqLp/6r+Z9FN/C'
    'K6ix6ip+gleos+oq/oJ/qLAWKgGCQGiyFiqBgmhosRYqQYJUaLMWKsGCfGiwliopgkJospYqqYJqaLGWKmmCVmizlirpgn5osFYqFYJBaLJWKp'
    'WCaWixVipVglVos1Yq1YJ9aLDWKj2CQ2iy0iSmwV28R2ES12iJ1il9gt9oi9Yp/YLw6Ig+KQOCyOiKPimDguToiT4pQ4Lc6Is+KcOC8uiIvikr'
    'gsroir4tr/sP7FP9V38TD9ngQfYkAsiAPxIAGEIBEkgWSQAlJBGggDQVqIQAbIBFnAQXbI6eXyckMeyAcFvIJQGIpCcSgJpaEslIeKXiWoAlWh'
    'OtSEWlAH6kJ9aAiNoSk0gxbQClpDG2gL7aEDdIRO0Bm6eD/Bz/AL9PBKy15eb+gL/b0BMMgb7A2BYd5wb4Q30hsFY7yx3nNvvDfBmwhF5RRvqj'
    'fNIznDmwmzYS7M9xbAIm+xt8RbCsu9FbDKW+2tgXWwwdsIm70tXhRs81540d4Ob6e3y9vt7UHb5+1HO+gdQjsCx+AEnIIzcA4uwCUY7l2F63AD'
    'bsItuA134C7ch4feI+8x2lN4jvO9hNfwFt4DFr/8sPkQA2JBHIgHCSAEiSAJJIMUkArSQBhIWpkWIpABMkEWcJAdckJuyCPzynwyvywgC8qWrr'
    'AsLIvKVq64LCFLQmlZRpaV5aACVIIqUBWqyxqyJuaov1dbfpiZunKEV1+O9BrKRrKxbCLHeF/KZnKs10K2lK3kV3ICZqmNbObaynayvZzqdZDf'
    'yWne97IT5qqz/FF2kT/JrvJn2U22cN1lDznf6yV7y0VeX9lP9pcD5HKvjPwwY2XlMDlcjpAj5Si5wRsjx8pxcrycICfKSXKynCKnymlyupwhZ8'
    'pZcracI+fKeXK+XCAXykVysVwil8plcrlcIVfKVXK1XCPXynVyvdwgN8pNcrPcIqPkVrlNbpfRcofcKXfJ3XKP3Cv3yf3ygDwoD8nD8og8Ko/J'
    '4/KEPClPydPyjDwrz8nz8oK8KC/Jy/KKvCqvyevyV3lD/iZvyt/lLfmHvC3/lHfkX/KuvCfvywfyoXwkH8sn8ql8Jp/LF/KlfCVfyzfyrXwn30'
    'vGrd9TUinlq0DFUDFVLBVbxVFxVTwVXyVQCVVIfaISqcQqiUqqkqnkKoVKqVKp1CqN0iqsjCJlVVqVTkVUepVBZVSZVGaVRWVVTmVT2VUOlVPl'
    'UrnVpyqPyqvyqfyqgCqoCqnCqogqqoqp4qqEKqlKqdKqjCqryqnyqoKqqCqpyqqK+kxVVdVUdVVD1VSfq1qqtqqjvlB1VT1VXzVQDVUj1Vg1UU'
    '3Vl6qZaq5aqJaqlfpKtVZfqzbqG9VWtVPt1beqg/pOdVTfq07qB9VZ/ai6qJ9UV/VOvVesuqseqqfqpXqrPqqv6qf6qwFqoBqkBqshaqgapoar'
    'EWqkGqVGqzFqrBqnxqsJaqKapCarKWqqmqamqxlqppqlZqs5aq6ap+arBWqhWqQWqyU41r8faeV/o37Of1E/9O+zH1PH1Ql1Up1Sp9UZdVadU+'
    'fhIlyGq3AdbsBNuAW34Q7chfvwUD1Sr9QT9VQ9U8/VC3ilXsPb/7gGAjd+6Svf9wM/hh/Tj+XH9uP4cf14fnw/gZ/QD/mf+In8xH4SP6mfzE/u'
    'p/BT+qn81H4aX/th3/jkWz+tn86P+On9DH5GP5Of2c/iZ/Wdn83P7uf4P9f/q/41hWbQAlpBa2gDbaE9dICO0Ak6QxfoCt2gO/SE3n4fv6/fz+'
    '/vD/AH+oP8wTAUhsNIGA1jYTxMhMkwFabDTJgNc2E+LITFsBSWw0pYDWthPWyEzRAF2yDa3wG7YA/sgwNwCI5AtH8cTsJpOAvn4SJchqtwHW7A'
    'TbgFt+EO3IX78BAew1N4Di/hNbyF94DXvkACLm8QA2JBHIgHCSAEiSBJkDRIFiQPUgQpg1RB6iBNoINwYAIKbJA2SBdEgvRBhiBjkCnIHGQJsg'
    'YuyBZkD3IEOYNcQe7g0yBPkDfIF+QPCgQFg0JB4aBIUDQoFhQPSgQlg1JB6aBMUDYoF5QPKgQVg0pB5aBK8FlQNagWVA9qBDWDz4NaQe2gTvBF'
    'UDeoF9QPGgQNg0ZB46BJ0PT/9fjMz5M3d911D91T99K9dR/dV/fT/fUAPVAP0oP1ED1UD9PD9Qg9Uo/So/UYPVaP0+P1BD1RT9KT9RQ9VU/T0/'
    'UMPVPP0rP1HD1Xz9Pz9QK9UC/Si/USvVQv08v1Cr1Sr9Kr9Rq9Vq/T6/UGvVFv0pv1Fh2lt+pteruO1jv0Tr1L79Z79F69T+/XB/RBfUgf1kf0'
    'UX1MH9cn9El9Sp/WZ/RZfU6f1xf0RX1JX9ZX9FV9TV/Xv+ob+jd9U/+ub+k/9G39p76j/9J39T19Xz/QD/Uj/Vg/0U/1M/1cv9Av9Sv9Wr/Rb/'
    'U7/V7zh5f7D4/3MBZpOAbEgjgQDxJACBJBEkgGKSAVpIEPG0FaiEAGyARZwEF2yAm5IQ/kgwJQCIpAMSgBpaAMlIMKUAmqQFWoDjWhFtSBulAf'
    'GkJjaArNoAW0gtbQBtpCe+gAHaETdIYu0BW6QXfoCb2hL/SHgTAYhsJwGAmjYSyMD08ITwxPCk8OTwlPDU8LTw/PCM+E2TAX5sNCWAxLYTmshN'
    'WwFtbDRtgMUbANomEn7Ia9sB8OwmE4CsfhJJyGs3AeLsJluArX4QbchFtwG+7AXbgPD+ExPIXn8BJeh9+E34bfhd+HORzLxDZxTFwTz8Q3CUxC'
    '8885hUlpUpnUJo3RJplJ/g85bIzJZDKbLCarcSabyW5yfJQLmIKmkClsipiippgp/lGuYCqaSqayqWI+M+VM+X/IVU01U93UMzVNA1PLNDJ1TB'
    'NTF7k+ckPkxsitzdemjfnGtDXtTHvz7Ud5s9li9psD5qA5ZC6aS+aleWXumL/Ma/PGdDc9zEAzyAw2Q8xQM8wMNyM+yhPNJDPZTDFTzTQz3cz4'
    'KC80i8xis8QsNcvMcrPio7zRbDKrTZRZa9aZ9WbD3/lDn6LMVrPNbDfRZofZaXaZ3WaP2Wv2/Wdfd5kj5qg5Zs6bC+akOWVOmzPmrDn3d/4wjs'
    'vmirlqrpnb5k9zw/xmbpq75pb54+/8YXx3zT1z3zwwD80j89g8MU/NM/PcvPh7/B/G/sS8M+8N48MenzekyKeAYlBMikWxKQ7FpXgUnxJQQgrR'
    'J5SIElMSSkrJKDmloJSUilJTGtJY+oaILKWldBSh9JSBMlImykxZKCs5ykbZKQflpFyUmz6lPJSX8lF+KkAFqRAVpiJUlIpRcSpBJakUlaYyVJ'
    'bKUXmqQBWpElWmKvQZVaVqVJ1qUE36nGpRbapDX1Bdqkf1qQE1pEbUmJpQU/qSmlFzakEtqRV9Ra3pa2pD31Bbakft6VvqQN9RR/qeOtEP1Jl+'
    'pC70E3Wln6kb/ULdqQf1pF7Um/pQX+pH/WkADaRBNJiG0FAaRsNpBI2kUTSaxtBYGkfjaQJNpEk0mabQVJpG02kGzaRZNJvm0FyaR/NpAS2kRb'
    'SYltBSWkbLaQWtpFW0mtbQWlpH62kDbaRNtJm2UBRtpW20naJpB+2kXbSb9tBe2kf76QAdpEN0mI7QUTpGx+kEnaRTdJrO0Fk6R+fpAl2kS3SZ'
    'rtBVukbX6Ve6Qb/RTfqdbtEfdJv+pDv0F92le3SfHtBDekSP6Qk9pWf0nF7QS3pFr+kNvaV39J4Yv3U8K62yvg1sDBvTxrKxbRwb18az8W0Cm9'
    'CG7Cc2kU1sk9ikNplNblPYlDaVTW3TWG3D1liy1qa16WzEprcZbEabyWa2WWxW62w2m93msDltLpvbfmrz2Lw2n81vC9iCtpAtbIvYoraYLW5L'
    '2JK2lC1ty9iytpwtbyvYiraSrWyr2M9QV81WtzVsTfu5rWVr2zr2C1vX1rP1bQPb0DayjW0T29R+aZvZ5raFbWlb2a9sa/u1bWO/sW1tO9vefv'
    'sv9/e0vWxv2weYK6v1kQ2RjZFNkc2RLZGoyNbItsj2SHRkR2RnZFdkd2RPZG9kX2R/5EDkYORQ5HDkSORo5FiEuVxMgd8g0innu8DFcDFdLBfb'
    'xXFxXTwX3yVwCV3IfeISucQuiUvqkrnkLoVL6VK51C6N03hQGkfOurQunYu49C6Dy+gyucwui8vqnMvmsrsmrik0c81dC9fStXJfwdfwDbRz7d'
    '23roP7znV037tO7gf40XVxP7mu7mfXzf3iurserif0hr7QHwbCYBgKw2EkjIaxMB4mwmSYCtNhJsyGuTAfFsJiWArLYSWshrWwHjbCZoiCbRAN'
    'O2E37IX9cBAOw1E4DifhNJyF83ARLsNVuA434Kb73d1yf7jb7k93x/3l7rp77r574B66R+6xe+KeumfuuXvhXrpX7rV74966d+69YzczNCs0Oz'
    'QnNDc0LzQ/tCC0MLQotDi0JLQ0tCy0PLQitDK0KrQ6tCa0NrQutD60IbQxtCm0ObQlFBXaGtoW2h6KDu0I7QztCu0O7Qkxpz5pOS2n4win5wyc'
    'kTNxZs7CWdlxNs7OOTgn5+Lc/Cnn4bycj/NzAS7IhbgBN+RG3JibcFP+kptxc27BLbkVf8Wt+Wtuw99wW27H7flb7sDfcUf+njvxD9yZf+Qu/B'
    'N35Z+5G//C3bkH9+Re3Jv7cF/ux/15AA/kQTyYh/BQHsbDeQSP5FE8msfwWB7H43kCT+RJPJmn8FSextN5Bs/kWTyb5/BcnsfzeQEv5EW8mJfw'
    'Ul7Gy3kFr+RVvJrX8Fpex+t5A2/kTbyZt3AUb+VtvJ2jeQfv5F28m/fwXt7H+/kAH+RDfJiP8FE+xsf5BJ/kU3yaz/BZPsfn+QJf5Et8ma/wVb'
    '7G1/lXvsG/8U3+nW/xH3yb/+Q7/Bff5Xt8nx/wQ37Ej/kJP+Vn/Jxf8Et+xa/5Db/ld/yemf8NWc4hRg=='))


def checksum(data, skip=()):
    total = 0
    for index, byte in enumerate(data):
        if index not in skip:
            total = ((total << 31 | total >> 1) + byte) & 0xffffffff
    return total


def layout(size):
    total = size // SECTOR
    shift = 3 if size <= 256 << 20 else 6 if size <= 32 << 30 else 8  # 4K, 32K ou 128K
    per = 1 << shift
    align = 8192 if size > 1 << 30 else 256  # Zone de données alignée sur 4 Mo
    fat_at = align // 2 if align < 2048 else 2048
    fat_len = ((total // per + 2) * 4 + SECTOR - 1) // SECTOR
    heap = (fat_at + fat_len + align - 1) // align * align
    return total, shift, fat_at, fat_len, heap, (total - heap) // per


def make(device, label='PIKVM'):
    with open(device, 'r+b', buffering=0) as file:
        size = file.seek(0, os.SEEK_END)
        total, shift, fat_at, fat_len, heap, clusters = layout(size)
        unit = SECTOR << shift
        bitmap_len = (clusters + 7) // 8
        bitmap_n, upcase_n = -(-bitmap_len // unit), -(-len(UPCASE) // unit)
        upcase_at = 2 + bitmap_n
        root = upcase_at + upcase_n
        used = root - 1  # Nombre de blocs occupés : table, majuscules, racine

        def put(offset, data):
            file.seek(offset)
            view = memoryview(data)
            while view:
                view = view[file.write(view):]

        # Efface l'ancien début (superbloc ext4 compris) avant d'écrire le reste.
        zero = bytes(1 << 20)
        for offset in range(0, heap * SECTOR, len(zero)):
            put(offset, zero[:heap * SECTOR - offset])

        fat = [0xfffffff8, 0xffffffff]
        for count in (bitmap_n, upcase_n, 1):
            first = len(fat)
            fat += list(range(first + 1, first + count)) + [0xffffffff]
        put(fat_at * SECTOR, struct.pack(f'<{len(fat)}I', *fat))

        bits = ((1 << used) - 1).to_bytes(used // 8 + 1, 'little')
        put(heap * SECTOR, bits.ljust(bitmap_n * unit, b'\0'))
        put(heap * SECTOR + (upcase_at - 2) * unit, UPCASE.ljust(upcase_n * unit, b'\0'))
        name = label.encode('utf-16-le')
        entries = (struct.pack('<BB22s8x', 0x83, len(label), name)
                   + struct.pack('<BB18xIQ', 0x81, 0, 2, bitmap_len)
                   + struct.pack('<B3xI12xIQ', 0x82, checksum(UPCASE), upcase_at, len(UPCASE)))
        put(heap * SECTOR + (root - 2) * unit, entries.ljust(unit, b'\0'))

        # Code de démarrage : INT 18h, le PC passe au support suivant.
        boot = (b'\xeb\x76\x90EXFAT   ' + bytes(53)
                + struct.pack('<QQIIIIIIHHBBBBB7x', 0, total, fat_at, fat_len, heap, clusters, root,
                              int.from_bytes(os.urandom(4), 'little'), 0x100, 0, 9, shift, 1, 0x80, 0)
                + b'\xcd\x18\xeb\xfe'.ljust(390, b'\xf4') + b'\x55\xaa')
        region = boot + (bytes(510) + b'\x55\xaa') * 8 + bytes(1024)
        region += struct.pack('<I', checksum(region, (106, 107, 112))) * 128
        put(12 * SECTOR, region)
        put(0, region)
        os.fsync(file.fileno())
