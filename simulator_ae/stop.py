import json
import os
import sys

sys.path.insert(0, os.path.join(os.environ["SNIPER_ROOT"], "scripts"))
import sim


class Stop:
    def setup(self, args):
        self.limit = int(args)
        self.done = False
        self.output = sim.config.get("general/output_dir")
        sim.util.EveryIns(100000, self.periodic, roi_only=True)

    def periodic(self, icount, delta):
        if self.done:
            return
        progress = {"instructions": icount, "requested": self.limit}
        with open(os.path.join(self.output, "progress.json"), "w") as stream:
            json.dump(progress, stream)
        if icount >= self.limit:
            self.done = True
            with open(os.path.join(self.output, "instruction_limit.json"), "w") as stream:
                json.dump(progress, stream)
            sim.control.set_roi(False)
            sim.control.abort()


sim.util.register(Stop())
