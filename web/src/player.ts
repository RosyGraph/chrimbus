export function play(fps: number, draw: (steps: number) => void) {
  const frameDuration = 1_000 / fps;
  let lastFrameTime: number | undefined;
  let requestId: number;

  function animate(time: number) {
    // Queue first so a draw that ends playback can cancel the next tick.
    requestId = requestAnimationFrame(animate);
    if (lastFrameTime === undefined) {
      lastFrameTime = time;
    }
    const elapsed = time - lastFrameTime;
    if (elapsed >= frameDuration) {
      draw(Math.floor(elapsed / frameDuration));
      lastFrameTime = time - (elapsed % frameDuration);
    }
  }

  requestId = requestAnimationFrame(animate);
  return () => cancelAnimationFrame(requestId);
}
