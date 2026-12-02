"""
Windows Bluetooth battery query via cfgmgr32.dll for Audio Auto-Mute Guardian.
"""
import ctypes
import re
import time
import logging
from typing import Optional, Union, List

from ..config import EARPHONE_KEYWORDS


class DEVPROPKEY(ctypes.Structure):
    """Windows Configuration Manager Device Property Key structure."""
    _fields_ = [
        ("fmtid_data1", ctypes.c_ulong),
        ("fmtid_data2", ctypes.c_ushort),
        ("fmtid_data3", ctypes.c_ushort),
        ("fmtid_data4", ctypes.c_ubyte * 8),
        ("pid", ctypes.c_ulong),
    ]


# DEVPKEY_Device_BatteryLifePercent: {104EA319-6EE2-4701-BD47-8DDBF425BBE5}, 2
PKEY_BATTERY_PERCENT = DEVPROPKEY(
    0x104EA319, 0x6EE2, 0x4701, (ctypes.c_ubyte * 8)(0xBD, 0x47, 0x8D, 0xDB, 0xF4, 0x25, 0xBB, 0xE5), 2
)
# DEVPKEY_Device_BatteryStatus: {104EA319-6EE2-4701-BD47-8DDBF425BBE5}, 3
PKEY_BATTERY_STATUS = DEVPROPKEY(
    0x104EA319, 0x6EE2, 0x4701, (ctypes.c_ubyte * 8)(0xBD, 0x47, 0x8D, 0xDB, 0xF4, 0x25, 0xBB, 0xE5), 3
)
# DEVPKEY_NAME: {B725F130-47EF-101A-A5F1-02608C9EEBAC}, 10
PKEY_NAME = DEVPROPKEY(
    0xB725F130, 0x47EF, 0x101A, (ctypes.c_ubyte * 8)(0xA5, 0xF1, 0x02, 0x60, 0x8C, 0x9E, 0xEB, 0xAC), 10
)
# DEVPKEY_Device_FriendlyName: {A45C254E-DF1C-4EFD-8020-67D146A850E0}, 14
PKEY_FRIENDLY_NAME = DEVPROPKEY(
    0xA45C254E, 0xDF1C, 0x4EFD, (ctypes.c_ubyte * 8)(0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0), 14
)


def query_bluetooth_battery(
    target_names: Optional[Union[str, List[str]]] = None,
    logger: Optional[logging.Logger] = None
) -> 'EarphoneBatteryInfo':
    """
    Queries Windows Configuration Manager (cfgmgr32.dll) for Bluetooth battery percentage.
    Reads PKEY_Device_BatteryLifePercent directly from the Windows PnP device tree.
    Zero external packages required; standard user permissions.
    """
    from .monitor import EarphoneBatteryInfo
    
    info = EarphoneBatteryInfo()

    if isinstance(target_names, str):
        target_names_list = [target_names]
    elif isinstance(target_names, (list, tuple)):
        target_names_list = list(target_names)
    else:
        target_names_list = []

    target_keywords = [t.lower().strip() for t in target_names_list if t and t.strip()]

    try:
        cfgmgr32 = ctypes.windll.cfgmgr32
        ULONG = ctypes.c_ulong

        buf_len = ULONG()
        res = cfgmgr32.CM_Get_Device_ID_List_SizeW(ctypes.byref(buf_len), None, 0)
        if res != 0 or buf_len.value <= 1:
            return info

        buf = ctypes.create_unicode_buffer(buf_len.value)
        res = cfgmgr32.CM_Get_Device_ID_ListW(None, buf, buf_len.value, 0)
        if res != 0:
            return info

        raw = ctypes.wstring_at(ctypes.addressof(buf), buf_len.value)
        dev_ids = [
            s for s in raw.split("\0")
            if s and (s.startswith("BTHENUM\\") or s.startswith("BTHLE\\") or s.startswith("BTH\\"))
        ]

        for did in dev_ids:
            dn = ULONG()
            if cfgmgr32.CM_Locate_DevNodeW(ctypes.byref(dn), did, 0) != 0:
                continue

            prop_type = ULONG()
            name_buf = ctypes.create_unicode_buffer(512)
            name_size = ULONG(512)

            r_name = cfgmgr32.CM_Get_DevNode_PropertyW(
                dn, ctypes.byref(PKEY_NAME), ctypes.byref(prop_type), ctypes.byref(name_buf), ctypes.byref(name_size), 0
            )
            dev_name = name_buf.value if r_name == 0 else ""

            if not dev_name:
                name_size = ULONG(512)
                r_fn = cfgmgr32.CM_Get_DevNode_PropertyW(
                    dn, ctypes.byref(PKEY_FRIENDLY_NAME), ctypes.byref(prop_type), ctypes.byref(name_buf), ctypes.byref(name_size), 0
                )
                if r_fn == 0:
                    dev_name = name_buf.value

            dev_name_lower = dev_name.lower()
            did_lower = did.lower()

            matched = False
            if not target_keywords:
                matched = any(kw in dev_name_lower for kw in EARPHONE_KEYWORDS)
            else:
                for kw in target_keywords:
                    # Strip common audio device wrapper prefixes (e.g. "Headphones (...)", "Headset (...)")
                    clean_kw = re.sub(
                        r"^(?:headphones|headset|earphones|earbuds|speakers|audio)\s*\((.*?)\)$",
                        r"\1",
                        kw,
                        flags=re.IGNORECASE
                    ).strip()
                    if clean_kw in dev_name_lower or clean_kw in did_lower or kw in dev_name_lower:
                        matched = True
                        break

            if not matched:
                continue

            prop_buf = (ctypes.c_ubyte * 512)()
            prop_size = ULONG(512)
            r_batt = cfgmgr32.CM_Get_DevNode_PropertyW(
                dn, ctypes.byref(PKEY_BATTERY_PERCENT), ctypes.byref(prop_type), prop_buf, ctypes.byref(prop_size), 0
            )

            if r_batt == 0 and prop_size.value >= 1:
                batt_val = int(prop_buf[0])
                if 0 <= batt_val <= 100:
                    info.device_name = dev_name or "Bluetooth Earphone"
                    info.last_updated = time.time()

                    charging_val: Optional[bool] = None
                    prop_size_st = ULONG(512)
                    r_st = cfgmgr32.CM_Get_DevNode_PropertyW(
                        dn, ctypes.byref(PKEY_BATTERY_STATUS), ctypes.byref(prop_type), prop_buf, ctypes.byref(prop_size_st), 0
                    )
                    if r_st == 0 and prop_size_st.value >= 1:
                        st_code = int(prop_buf[0])
                        if st_code == 3:
                            charging_val = True
                        elif st_code in (1, 2):
                            charging_val = False

                    if any(k in dev_name_lower or k in did_lower for k in ("left", "(l)", "- l", "_l_")):
                        info.left = batt_val
                        info.charging_left = charging_val
                    elif any(k in dev_name_lower or k in did_lower for k in ("right", "(r)", "- r", "_r_")):
                        info.right = batt_val
                        info.charging_right = charging_val
                    elif any(k in dev_name_lower or k in did_lower for k in ("case", "charging case", "(c)", "_case_")):
                        info.case = batt_val
                        info.charging_case = charging_val
                    else:
                        info.overall = batt_val
                        info.charging_overall = charging_val

        return info
    except Exception as e:
        if logger:
            logger.debug("Failed querying Bluetooth battery from cfgmgr32: %s", e)
        return info