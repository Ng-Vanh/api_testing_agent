// Active review time per question. Hidden tabs and other questions do not count.
export class ReviewTimer {
  constructor(now = () => performance.now()) {
    this.now = now;
    this.spent = new Map();
    this.key = null;
    this.visible = true;
    this.since = null;
  }

  settle() {
    if (this.since === null) return;
    const elapsed = this.now() - this.since;
    this.spent.set(this.key, (this.spent.get(this.key) ?? 0) + elapsed);
    this.since = null;
  }

  run() {
    if (this.key !== null && this.visible) this.since = this.now();
  }

  focus(key) {
    this.settle();
    this.key = key;
    this.run();
  }

  setVisible(visible) {
    this.settle();
    this.visible = visible;
    this.run();
  }

  seconds(key) {
    const running = this.key === key && this.since !== null ? this.now() - this.since : 0;
    return Math.round(((this.spent.get(key) ?? 0) + running) / 100) / 10;
  }

  // Call once the answer is saved: a failed save must keep the time already spent.
  clear(key) {
    if (this.key === key) this.settle();
    this.spent.delete(key);
    if (this.key === key) this.run();
  }
}
