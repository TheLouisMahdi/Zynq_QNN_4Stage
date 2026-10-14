#ifndef ZQNN_QNN_ACCEL_HPP
#define ZQNN_QNN_ACCEL_HPP

#include <ap_axi_sdata.h>
#include <ap_int.h>
#include <hls_stream.h>
#include <stdint.h>

#include "qnn_core.hpp"

typedef ap_axiu<64, 0, 0, 0> qnn_axis64_t;

void qnn_accel(hls::stream<qnn_axis64_t> &s_axis,
               hls::stream<qnn_axis64_t> &m_axis,
               uint32_t command,
               uint64_t job_id,
               uint32_t config_version,
               uint32_t input_bytes,
               uint32_t output_bytes,
               uint32_t &status,
               uint32_t &error_flags,
               uint32_t &cycle_count,
               uint32_t &active_config_version,
               uint32_t &hw_version);

#endif
