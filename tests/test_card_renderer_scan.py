import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_renderer import InfoCardRenderer


def run_test():
    renderer = InfoCardRenderer({}, 1080, 1920)

    zh_tokens = renderer._scan_title_tokens("四位大师的思维精华")
    assert [token for token, _, _ in zh_tokens] == list("四位大师的思维精华")

    mixed_tokens = renderer._scan_title_tokens("AI增长 2026")
    assert [token for token, _, _ in mixed_tokens] == ["AI", "增", "长", " ", "2026"]

    print("✅ 中文扫光切分测试通过")


if __name__ == "__main__":
    run_test()

