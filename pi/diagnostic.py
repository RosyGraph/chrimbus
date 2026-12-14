import argparse
import time

import board
import neopixel


PIXEL_COUNT = 250
PIXEL_DELAY_SECONDS = 0.5
WHITE_TEST_BRIGHTNESS = 0.65
WHITE_TEST_SECONDS = 10


def main(white_test=False, grb_test=False):
    brightness = WHITE_TEST_BRIGHTNESS if white_test else 1.0
    pixels = neopixel.NeoPixel(
        board.D18, PIXEL_COUNT, brightness=brightness, auto_write=False
    )
    try:
        if white_test:
            pixels.fill((255, 255, 255))
            pixels.show()
            time.sleep(WHITE_TEST_SECONDS)
        elif grb_test:
            for i in range(3):
                c = [0, 0, 0]
                c[i] = 255
                pixels.fill(tuple(c))
                pixels.show()
                time.sleep(WHITE_TEST_SECONDS // 3)
        else:
            for index in range(len(pixels)):
                pixels.fill((0, 0, 0))
                pixels[index] = (255, 255, 255)
                pixels.show()
                time.sleep(PIXEL_DELAY_SECONDS)
    finally:
        pixels.fill((0, 0, 0))
        pixels.show()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--white-test",
        action="store_true",
        help="light all 250 pixels white at 65%% brightness for 10 seconds",
    )
    parser.add_argument(
        "--grb-test",
        action="store_true",
        help="test each g r b full",
    )
    args = parser.parse_args()
    main(white_test=args.white_test, grb_test=args.grb_test)
