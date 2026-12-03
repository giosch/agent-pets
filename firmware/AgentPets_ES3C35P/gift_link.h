#pragma once
#include <cJSON.h>
void giftBegin();
void giftTick();
bool giftCommand(const cJSON* root);
bool giftFinish();
bool giftBusy();
bool giftWelcome();
bool giftRearm();
const char* giftUnit();
bool giftBootHealthy();
