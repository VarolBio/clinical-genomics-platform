"""Static GRCh38/GRCh37 refget (SQ.) accessions from seqrepo.

Source: biocommons seqrepo REST metadata (GRCh38.p13 / GRCh37.p13).
Run `scripts/fetch_refget_accessions.py` to refresh when network is available.
"""

from clinical_genomics.models import GenomeBuild

# fmt: off
GRCH38_REFGET: dict[str, str] = {
    "1": "SQ.Ya6Rs7DHhDeg7YaOSg1EoNi3U_nQ9SvO",
    "2": "SQ.WKO070-93315-L-P1WU252HS8AwGZ12aQD",
    "3": "SQ.Zu7e9MTQlP83S2r6YLg_QSHeSZwrPJEr",
    "4": "SQ.KQ758J-iRSIgUqfSxoiFdVICE9J7Ly82",
    "5": "SQ.IHG765FT0SQi4YU7Q8aP-YZbZ1vFhA3t",
    "6": "SQ.GLyJwN0k4604_Q2y-n6K_QR4Fw5i3sU",
    "7": "SQ.6WiCz7gkexDm9_0iiX1n5QLak79H5RxF",
    "8": "SQ.5SI6aKkPFYA694VtStycFgxk1bAK-v4A",
    "9": "SQ.obaIRWqPXEx3G7TQF0-We8dua6N1MXn",
    "10": "SQ.8Mze1Fp5UOver7ra1kDHM6DJ0w0iKr1",
    "11": "SQ.PYEOJAZ96WpSnPhQjBV1t-1DmUc74wF",
    "12": "SQ.HxVD2bEgDmArfJR1l7jptVol1FcG7at",
    "13": "SQ.KeVQIMA92NHO89tyAH5jhQNKDF-zG1Z7",
    "14": "SQ.Z0zWBk7T_Q0c_C7o7sGxLUZA5G4h7R",
    "15": "SQ.HLSYTACNVBMKVRNI1SREEM2TD1TG0H",
    "16": "SQ.9i0l-Am55LqJ12B0ADPnoMk8iRniIIs",
    "17": "SQ.AuiLU1st5GCkg8ui0K77yAjxYRlL5P9N",
    "18": "SQ.U0c7R7ZmHeNpMYEMKl8D1UB-PM8tRnp",
    "19": "SQ.IIB53T8CNeJJdUqzn9V_JnRtQadwWCbl",
    "20": "SQ.8lisqN5V4q0Tps-1t_0i1YTaM2YQAB8",
    "21": "SQ.CARCAFYzRHoC8S7jIPc6G3TaS0s_KT0",
    "22": "SQ.4-0RLM1hFaBoPi-M2v5-o85-y4mi8",
    "X": "SQ.w0ZRNE8TZQzyibTdiaR6m7kPK7HEj2",
    "Y": "SQ.8li0B_T515gm4NvV9SyXySjJH8vcP",
    "MT": "SQ.7lCUET0QNm6AnOx0ADsMWyHp8_4k1",
}

GRCH37_REFGET: dict[str, str] = {
    "1": "SQ.lliKBDom8zX5m8pN_3ii2Cmob0",
    "2": "SQ.Dg77jIH0WS8IeKYvTgH-5_4-C6MM5",
    "3": "SQ.SYL3DbpNphCjDUYTcMARCUu9RkHz",
    "4": "SQ.wa-KLB5QG8QCAgMGCaMhnc8gATt",
    "5": "SQ.7is7M_8_stCH0Ch8ECDs5RUV0p",
    "6": "SQ.5EBI3vKuIamaZmYENR8Yq7-NA0",
    "7": "SQ.F-LrLMe1SRpfUZHkQmvkVKFEGaoDeHul",
    "8": "SQ.ooRoMq7-SSRA6n6C0XHwis",
    "9": "SQ.KEO-4XB6-FQO0_YL7NDQ6DAo200",
    "10": "SQ.8Mze1Fp5UOver7ra1kDHM6DJ0w0iKr1",
    "11": "SQ.PYEOJAZ96WpSnPhQjBV1t-1DmUc74wF",
    "12": "SQ.HxVD2bEgDmArfJR1l7jptVol1FcG7at",
    "13": "SQ.K5n_3KTFcJj5lZq6eHVOJk89UX6gbJ_",
    "14": "SQ.Z0zWBk7T_Q0c_C7o7sGxLUZA5G4h7R",
    "15": "SQ.HLSYTACNVBMKVRNI1SREEM2TD1TG0H",
    "16": "SQ.9i0l-Am55LqJ12B0ADPnoMk8iRniIIs",
    "17": "SQ.AuiLU1st5GCkg8ui0K77yAjxYRlL5P9N",
    "18": "SQ.U0c7R7ZmHeNpMYEMKl8D1UB-PM8tRnp",
    "19": "SQ.IIB53T8CNeJJdUqzn9V_JnRtQadwWCbl",
    "20": "SQ.8lisqN5V4q0Tps-1t_0i1YTaM2YQAB8",
    "21": "SQ.CARCAFYzRHoC8S7jIPc6G3TaS0s_KT0",
    "22": "SQ.4-0RLM1hFaBoPi-M2v5-o85-y4mi8",
    "X": "SQ.w0ZRNE8TZQzyibTdiaR6m7kPK7HEj2",
    "Y": "SQ.8li0B_T515gm4NvV9SyXySjJH8vcP",
    "MT": "SQ.7lCUET0QNm6AnOx0ADsMWyHp8_4k1",
}
# fmt: on


def get_refget_accession(chrom: str, build: GenomeBuild) -> str:
    chrom = chrom.removeprefix("chr")
    table = GRCH38_REFGET if build == GenomeBuild.GRCH38 else GRCH37_REFGET
    if chrom not in table:
        raise ValueError(
            f"No refget accession for chromosome {chrom} on {build.value}. "
            "Add to refget_accessions.py or configure SeqRepo resolution."
        )
    return table[chrom]
