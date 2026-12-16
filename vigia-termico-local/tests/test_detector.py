"""Pruebas del detector (sin modelo). Ventanas tomadas de data/ventanas_prueba.json."""
import json
from pathlib import Path

import pytest

from vigia.detector import LecturaInvalida, detectar_estado

V = {v["caso"]: v for v in json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "ventanas_prueba.json").read_text(encoding="utf-8"))}


@pytest.mark.parametrize("caso,esperado", [
    ("P1", "ALARMA"), ("P2", "NORMAL"), ("P3", "ALARMA"), ("P4", "NORMAL"), ("P5", "VERIFICAR_SENSOR")])
def test_estado(caso, esperado):
    r = detectar_estado(V[caso]["circuito"], V[caso]["lecturas"])
    assert r["estado"] == esperado


def test_c07_evidencia():
    r = detectar_estado("C07", V["P1"]["lecturas"])
    assert (r["t5"], r["i5"], r["actual"]) == (70.33, 90.82, 79.69)


def test_faltante_se_arrastra():
    r = detectar_estado("C01", V["P4"]["lecturas"])
    assert r["t5"] == 39.64 and r["faltantes"] == 1


def test_malformada_se_rechaza():
    with pytest.raises(LecturaInvalida, match="temperatura_C no es numérico"):
        detectar_estado("C04", V["P6"]["lecturas"])


def test_circuito_invalido():
    with pytest.raises(LecturaInvalida):
        detectar_estado("C99", V["P2"]["lecturas"])
