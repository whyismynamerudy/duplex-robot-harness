import { Simulation } from './simulation.mjs';
import { workspace } from './scene.mjs';
// Keep simulator objects, events and raycast geometry out of the agent UI.
// Only joint-derived tool pose, commanded operations and gripper feedback
// accompany the single RGB image. Bin A/B are pre-taught controller goals.
export function bench(host) {
  let sim = new Simulation();
  const camera = workspace(host, sim, null, true);
  return {
    capture: (pan) => camera.capture(sim, pan),
    project: camera.project,
    step: (dt) => sim.step(dt),
    read: () => ({
      time: sim.time,
      phase: sim.phase,
      held: sim.held,
      tool: { ...sim.tool },
      busy: !!sim.target,
      stopped: sim.stopped,
    }),
    reset() {
      const stopped = sim.stopped;
      sim = new Simulation();
      if (stopped) sim.command('stop');
    },
    act(type, arg) {
      if (type === 'pick' || type === 'transfer')
        return sim.observedPick(arg.id, arg, type === 'transfer' ? arg.bin : null);
      if (type === 'shift') {
        sim.command(type, arg);
        return true;
      } // perturbation has no observation channel
      return sim.command(type, arg);
    },
  };
}
