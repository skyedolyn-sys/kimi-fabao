"""直接从 PDF 提取结构的示例脚本."""

from pathlib import Path

from kimi_fabao.parsers import UnifiedParser
from kimi_fabao.extractors import LLMExtractor
from kimi_fabao.extractors.llm_extractor import LLMConfig

# 示例：处理 PDF
file_path = Path(__file__).parent.parent.parent / "tests" / "fixtures" / "sample_contract.pdf"

# Step 1: 解析
parser = UnifiedParser()
document = parser.parse(file_path)
print(f"Block count: {document.block_count}")
print(f"First block: {document.blocks[0].text[:50] if document.blocks else 'N/A'}")

# Step 2: 提取结构
config = LLMConfig.from_env()
extractor = LLMExtractor(config)
sections = extractor.extract(document)

print(f"Sections found: {len(sections)}")
for section in sections:
    print(f"  Level {section.level} | {section.heading}")