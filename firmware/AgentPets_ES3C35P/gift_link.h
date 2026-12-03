#pragma once
#include <cJSON.h>
void giftBegin();
void giftTick();
bool giftCommand(const cJSON* root);
bool giftBusy();
bool giftWelcome();
void giftRearm();
const char* giftUnit();
bool giftBootHealthy();
