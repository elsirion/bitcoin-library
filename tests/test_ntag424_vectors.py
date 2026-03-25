import unittest

from Crypto.Cipher import AES
from Crypto.Hash import CMAC


def aes_cmac(key: bytes, message: bytes) -> bytes:
    cmac = CMAC.new(key=key, ciphermod=AES)
    cmac.update(message)
    return cmac.digest()


def truncate_sdm_cmac(full_cmac: bytes) -> bytes:
    if len(full_cmac) != 16:
        raise ValueError("full_cmac must be exactly 16 bytes")
    return bytes(full_cmac[i] for i in range(1, 16, 2))


class TestNtag424SunVectors(unittest.TestCase):
    """Vectors from NXP AN12196 (Rev. 2.0)."""

    def test_table_1_sdm_mac_vector(self) -> None:
        # Table 1 / Figure 2 example values.
        k_sdm_file_read = bytes.fromhex("00" * 16)
        uid = bytes.fromhex("04DE5F1EACC040")
        read_ctr = bytes.fromhex("3D0000")

        sv2 = bytes.fromhex("3CC300010080") + uid + read_ctr
        self.assertEqual(sv2.hex().upper(), "3CC30001008004DE5F1EACC0403D0000")

        k_ses_sdm_file_read_mac = aes_cmac(k_sdm_file_read, sv2)
        self.assertEqual(
            k_ses_sdm_file_read_mac.hex().upper(),
            "3FB5F6E3A807A03D5E3570ACE393776F",
        )

        # CMAC over empty SDMMAC input in this specific AN12196 URL configuration.
        full_cmac = aes_cmac(k_ses_sdm_file_read_mac, b"")
        sdm_mac = truncate_sdm_cmac(full_cmac)
        self.assertEqual(sdm_mac.hex().upper(), "94EED9EE65337086")

    def test_table_3_sdm_enc_key_derivation_vector(self) -> None:
        # Table 3 example values.
        k_sdm_meta_read = bytes.fromhex("00" * 16)
        uid = bytes.fromhex("04958CAA5C5E80")
        read_ctr = bytes.fromhex("010000")

        sv1 = bytes.fromhex("C33C00010080") + uid + read_ctr
        self.assertEqual(sv1.hex().upper(), "C33C0001008004958CAA5C5E80010000")

        k_ses_sdm_file_read_enc = aes_cmac(k_sdm_meta_read, sv1)
        self.assertEqual(
            k_ses_sdm_file_read_enc.hex().upper(),
            "8097D73344D53F963B09E23E03B62336",
        )


if __name__ == "__main__":
    unittest.main()
