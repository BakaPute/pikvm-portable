#ifndef PORTABLE_TELEMETRY_H
#define PORTABLE_TELEMETRY_H

#include "control.h"

void telemetry_system(Message *message, bool actions);
void telemetry_resources(uint8_t out[11]);
void telemetry_network(Message *message);
void telemetry_storage(Message *message);
bool storage_idle(void);
bool hold_storage(void);
void release_storage(void);

#endif
