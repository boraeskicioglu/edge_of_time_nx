"""Adapt the two pinned Xenia/ReXGlue XMA units for the EOT deko executable."""
import hashlib
from pathlib import Path
import sys
from prepare_deko_backend import ROOT, replace

def main(dest):
    pins = {"xma_decoder.cpp": "00218ec5cfea039592b9598a32064012090d149e84f0f77ab5ded407618cdb3e",
            "xma_context.cpp": "53d7786128c79e4e94775d0b48290e8431dab572f9f7b019122859d273cfd6cf",
            "xboxkrnl_audio_xma.cpp": "56267e29d33816b49e168c12e2e234ade1ad450562bd4b329b8ea449db71d477"}
    for name, digest in pins.items():
        folder = "kernel/xboxkrnl" if name.startswith("xboxkrnl") else "audio"
        source = ROOT / "sources/sa2-nx/sdk/src" / folder / name
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
        text = source.read_text(encoding="utf-8")
        if name == "xma_decoder.cpp":
            text = replace(text, "#include <atomic>", "#include <atomic>\n#include <switch.h>")
            start = text.index("int64_t NowNs() {")
            end = text.index("void MarkPending", start)
            text = text[:start] + """// Deadpool / Ultimate Base: publish pending work before checking the sleep flag.
std::atomic<bool> worker_waiting{false};
bool AnyPending() {
  for (auto& word : g_pending)
    if (word.load(std::memory_order_seq_cst)) return true;
  return false;
}
int64_t NowNs() { return armTicksToNs(armGetSystemTick()); }
""" + text[end:]
            text = replace(text, "context_id % 32), std::memory_order_release);",
                           "context_id % 32), std::memory_order_seq_cst);")
            start = text.index("int64_t NowMsXma() {")
            end = text.index("void MaxXma", start)
            text = text[:start] + """int64_t NowMsXma() { return NowNs() / 1000000; }
uint64_t FromNs(int64_t before) { return NowNs() - before; }

""" + text[end:]
            text = text.replace("std::chrono::steady_clock::now()", "NowNs()")
            text = replace(text, "      work_event_->Set();\n    }\n    for (int i = 0; kicked_value",
                           "      if (worker_waiting.load(std::memory_order_seq_cst)) work_event_->Set();\n    }\n    for (int i = 0; kicked_value")
            text = replace(text, "    rex::thread::Wait(work_event_.get(), false);", """    worker_waiting.store(true, std::memory_order_seq_cst);
    if (!AnyPending()) rex::thread::Wait(work_event_.get(), false);
    worker_waiting.store(false, std::memory_order_seq_cst);""")
            # A kick register covers exactly one 32-context word. Publish it once.
            a = text.index("      uint32_t marked = kicked_value;")
            b = text.index("      g_pending_from_ns", a)
            text = text[:a] + "      g_pending[base_context_id / 32].fetch_or(kicked_value, std::memory_order_seq_cst);\n" + text[b:]
            a = text.index("void MarkPending")
            b = text.index("// Returns true", a)
            text = text[:a] + text[b:]
        elif name.startswith("xboxkrnl"):
            text = '#include "xma_fields.h"\n' + text
            for field, word, mask, value in [
                ("output_buffer_read_offset", 9, "31u", "value"),
                ("input_buffer_read_offset", 2, "0x03ffffffu", "value"),
                ("output_buffer_valid", 1, "1u<<31", "1u<<31"),
                ("input_buffer_0_valid", 0, "1u<<20", "1u<<20"),
                ("input_buffer_1_valid", 0, "1u<<21", "1u<<21"),
            ]:
                old_value = "1" if field.endswith("_valid") else "value"
                text = replace(text, f"  XMA_CONTEXT_DATA context(context_ptr);\n  context.{field} = {old_value};\n  context.Store(context_ptr);",
                               f"  eot::nx::deko::UpdateXmaWord(context_ptr, {word}, {mask}, {value});")
        else:
            text = '#include "xma_fields.h"\n' + text
            # The output read cursor is updated by the guest during decode. Publish
            # only decoder-owned fields; never write the guest-owned cursor word.
            start = text.index("  XMA_CONTEXT_DATA fresh(context_ptr);", text.index("void XmaContext::StoreContextMerged("))
            end = text.index("  fresh.Store(context_ptr);", start) + len("  fresh.Store(context_ptr);")
            text = text[:start] + "  eot::nx::deko::PublishXmaProgress(context_ptr, initial_data, data);" + text[end:]
            # No timestamp is needed until a silence starts or ends.
            text = replace(text, "  const auto now = std::chrono::steady_clock::now();\n  if (!produced)", "  if (!produced)")
            text = replace(text, "      silence_from_ = now;", "      silence_from_ = std::chrono::steady_clock::now();")
            text = replace(text, "duration<double, std::milli>(now - silence_from_)", "duration<double, std::milli>(std::chrono::steady_clock::now() - silence_from_)")
        dest.mkdir(parents=True, exist_ok=True)
        out = dest / name
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            out.write_text(text, encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main(Path(sys.argv[1]))
