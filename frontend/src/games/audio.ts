export class GameAudio {
  context: AudioContext | null = null;
  enabled = false;
  async toggle() {
    this.enabled = !this.enabled;
    if (this.enabled) {
      this.context ??= new AudioContext();
      await this.context.resume();
      this.play("next");
    }
    return this.enabled;
  }
  play(kind: "jump" | "impact" | "shield" | "fall" | "win" | "next") {
    if (!this.enabled || !this.context || this.context.state !== "running")
      return;
    const notes =
      kind === "win"
        ? [523, 659, 784, 1047]
        : kind === "shield"
          ? [880, 1320]
          : kind === "fall"
            ? [240, 160, 80]
            : kind === "impact"
              ? [100, 65]
              : kind === "jump"
                ? [350, 650]
                : [440, 554];
    notes.forEach((hz, i) => {
      const ctx = this.context!,
        o = ctx.createOscillator(),
        gain = ctx.createGain(),
        start = ctx.currentTime + i * 0.08;
      o.type = kind === "impact" ? "triangle" : "square";
      o.frequency.setValueAtTime(hz, start);
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(0.035, start + 0.008);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.14);
      o.connect(gain);
      gain.connect(ctx.destination);
      o.start(start);
      o.stop(start + 0.15);
    });
  }
  dispose() {
    this.context?.close();
    this.context = null;
    this.enabled = false;
  }
}
