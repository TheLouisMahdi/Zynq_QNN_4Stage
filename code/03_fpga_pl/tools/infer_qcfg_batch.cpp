/* Host-native numeric evaluator of the unchanged deployed P8 core.
 * This is not a board executable or a hardware performance measurement. */
#include "qnn_core.hpp"
#include <array>
#include <fstream>
#include <iostream>
#include <iterator>
#include <vector>
int main(int argc, char **argv) {
    if (argc != 4) { std::cerr << "usage: infer_qcfg_batch config.qcfg rgb_frames.bin logits_i32.bin\n"; return 2; }
    std::ifstream cf(argv[1], std::ios::binary);
    if (!cf) return 2;
    std::vector<uint8_t> cfg((std::istreambuf_iterator<char>(cf)), std::istreambuf_iterator<char>());
    if (cfg.size() < 32) return 2;
    const uint32_t version = uint32_t(cfg[8]) | uint32_t(cfg[9]) << 8 | uint32_t(cfg[10]) << 16 | uint32_t(cfg[11]) << 24;
    qnn_core_state_t state{};
    if (qnn_core_load_config(&state, cfg.data(), cfg.size(), version) != QNN_STATUS_OK) return 3;
    std::ifstream input(argv[2], std::ios::binary);
    std::ofstream output(argv[3], std::ios::binary);
    if (!input || !output) return 2;
    std::array<uint8_t, QNN_INPUT_BYTES> rgb{};
    std::array<int8_t, QNN_INPUT_BYTES> pixels{};
    int32_t logits[QNN_OUTPUT_CLASSES];
    unsigned frames = 0;
    while (input.read(reinterpret_cast<char *>(rgb.data()), rgb.size())) {
        for (unsigned i = 0; i < rgb.size(); ++i) {
            const int numerator = (int(rgb[i]) * 2 - 255) * 127;
            pixels[i] = static_cast<int8_t>(numerator >= 0 ? (numerator + 127) / 255 : -((-numerator + 127) / 255));
        }
        if (qnn_core_infer(&state, pixels.data(), logits, nullptr) != QNN_STATUS_OK) return 4;
        for (auto value : logits) {
            const uint32_t v = static_cast<uint32_t>(value);
            const char bytes[4] = {char(v), char(v >> 8), char(v >> 16), char(v >> 24)};
            output.write(bytes, 4);
        }
        ++frames;
    }
    if (input.gcount() != 0 || !input.eof() || !output || frames == 0) return 5;
    std::cout << "P8 numeric evaluation frames=" << frames << " scope=host-native\n";
    return 0;
}
