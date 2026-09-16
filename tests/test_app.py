from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_ui_search_open_statistics_restart(stored, monkeypatch):
    monkeypatch.setenv("IR_HW1_DATA_DIR", str(stored))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    app.text_input(key="query").set_value("cancer treatment")
    app.button[0].click().run()
    assert not app.exception
    assert any(m.label == "符合文章" and m.value == "1" for m in app.metric)
    app.button(key="open_PMC2").click().run()
    assert not app.exception
    assert any(m.label == "單字數" and m.value == "3" for m in app.metric)
    assert len(app.tabs) == 3
    app.radio(key="view").set_value("語料概覽").run()
    assert not app.exception
    assert len(app.dataframe) >= 1
    # Fresh Streamlit session reads the persisted corpus without fetching XML.
    again = AppTest.from_file(str(APP), default_timeout=30).run()
    again.text_input(key="query").set_value("cancer treatment")
    again.selectbox(key="mode").set_value("OR")
    again.button[0].click().run()
    assert any(m.label == "符合文章" and m.value == "3" for m in again.metric)


def test_ui_empty_unknown_and_missing_data(stored, tmp_path, monkeypatch):
    monkeypatch.setenv("IR_HW1_DATA_DIR", str(stored))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.text_input(key="query").set_value("... ")
    app.button[0].click().run()
    assert any("有效關鍵字" in i.value for i in app.info)
    app.text_input(key="query").set_value("nonexistent")
    app.button[0].click().run()
    assert any("找不到" in i.value for i in app.info)
    assert not app.exception
    monkeypatch.setenv("IR_HW1_DATA_DIR", str(tmp_path / "empty"))
    empty = AppTest.from_file(str(APP), default_timeout=30).run()
    assert any("尚無文章" in w.value for w in empty.warning)
    assert not empty.exception
