"""直接从 Word 提取结构的示例脚本."""

from pathlib import Path

from kimi_fabao.parsers import UnifiedParser
from kimi_fabao.extractors import LLMExtractor
from kimi_fabao.extractors.llm_extractor import LLMConfig

file_path = Path(__file__).parent.parent.parent / "tests" / "fixtures" / "sample_contract.docx"

parser = UnifiedParser()
document = parser.parse(file_path)
print(f"Block count: {document.block_count}")

config = LLMConfig.from_env()
extractor = LLMExtractor(config)
sections = extractor.extract(document)

print(f"Sections found: {len(sections)}")
for section in sections:
    print(f"  Level {section.level} | {section.heading}")