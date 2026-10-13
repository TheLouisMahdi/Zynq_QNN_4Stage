#ifndef ZQNN_PHY_MOCK_H
#define ZQNN_PHY_MOCK_H
#include <stdint.h>
typedef struct { int unused; } XEmacPs;
#define XST_SUCCESS 0
#define XST_FAILURE 1
int XEmacPs_PhyRead(XEmacPs *, uint32_t, uint32_t, uint16_t *);
int XEmacPs_PhyWrite(XEmacPs *, uint32_t, uint32_t, uint16_t);
#endif
