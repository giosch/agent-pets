#pragma once
#include <Arduino.h>
uint32_t petUsbGeneration();
#if ARDUINO_USB_MODE
#define PetSerial Serial
#else
#include <USB.h>
#include <USBCDC.h>
extern USBCDC PetSerial;
#endif
