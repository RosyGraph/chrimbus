import time

import board
import neopixel


PIXEL_COUNT = 250
PIXEL_DELAY_SECONDS = 0.5


def main():
    pixels = neopixel.NeoPixel(board.D18, PIXEL_COUNT, auto_write=False)
    try:
        for index in range(len(pixels)):
            pixels.fill((0, 0, 0))
            pixels[index] = (255, 255, 255)
            pixels.show()
            time.sleep(PIXEL_DELAY_SECONDS)
    finally:
        pixels.fill((0, 0, 0))
        pixels.show()


if __name__ == "__main__":
    main()
