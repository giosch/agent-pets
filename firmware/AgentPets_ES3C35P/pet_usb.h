#pragma once
#include <Arduino.h>
#if ARDUINO_USB_MODE
#define PetSerial Serial
#else
#include <USB.h>
#include <USBCDC.h>
extern USBCDC PetSerial;
#endif
