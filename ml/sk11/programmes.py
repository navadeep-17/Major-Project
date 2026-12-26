"""Careers a study programme prepares for, from the NCES and BLS programme to occupation table.

Published by a different body than every input and training label. Used once, for evaluation.
"""

import re
from collections import defaultdict
from zipfile import ZipFile

import torch
from defusedxml import ElementTree

from ml.sk11.data import LABELS

FILE = "CIP2020_SOC2018_Crosswalk.xlsx"
SHA256 = "ba3d59a191b9d977a5c457a66b9348c4f2f7963aafacf72c0b80113b46bf0ab8"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def rows():
    with ZipFile(LABELS / FILE) as z:
        text = [
            "".join(t.text or "" for t in item.iter(NS + "t"))
            for item in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si")
        ]
        sheet = ElementTree.fromstring(z.read("xl/worksheets/sheet2.xml"))
    for row in sheet.iter(NS + "row"):
        cells = [c.find(NS + "v") for c in row.iter(NS + "c")]
        yield [text[int(v.text)] if v is not None else "" for v in cells]


def relevance(codes):
    """Shared programmes, each worth one over the occupations it leads to.

    A broad programme therefore says little. Specialities of one occupation share a code in this
    table, so they match by definition and are returned as a mask to leave out.
    """
    leads = defaultdict(set)
    for programme, _, occupation, _ in rows():
        if re.fullmatch(r"\d\d\.\d{4}", programme) and re.fullmatch(r"\d\d-\d{4}", occupation):
            leads[programme].add(occupation)
    leads = {p: o for p, o in leads.items() if "99-9999" not in o}
    places = defaultdict(list)
    for j, code in enumerate(codes):
        places[code[:7]].append(j)
    table = torch.zeros(len(leads), len(codes))
    for k, (_, occupations) in enumerate(sorted(leads.items())):
        for occupation in occupations:
            table[k, places[occupation]] = 1
    weight = 1 / torch.tensor([len(o) for _, o in sorted(leads.items())]).float()
    same = torch.tensor([[a[:7] == b[:7] for b in codes] for a in codes])
    return (table.T * weight) @ table * ~same, same
