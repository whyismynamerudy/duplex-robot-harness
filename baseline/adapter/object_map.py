"""Episode-local, persistent object geometry from registered RGB-D segments."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from .pose import PoseTrack, align, sample


class ObjectMap:
    # Stored in metres around the estimated anchor, axes fixed at the mark.
    resolution = .003
    capacity = 4096
    cameras = {'head':1, 'left_wrist':2, 'right_wrist':4}

    def __init__(self, anchor, reference, tick):
        self.anchor = np.array(anchor, dtype=float)
        self.tick = tick
        self.cells = {}
        self.pending = {}
        for point in reference[:self.capacity]-self.anchor:
            self.cells[self.key(point)] = (point.copy(),1,tick,1)
        self.seed_count = len(self.cells)

    def key(self,point):
        return tuple(np.floor(point/self.resolution).astype(int))

    def points(self):
        return np.array([c[0] for c in self.cells.values()]).reshape(-1,3)+self.anchor

    def integrate(self,tick,clouds,r,t):
        if tick <= self.tick:
            raise ValueError('duplicate or out of order map update')
        self.tick = tick
        # No votes from separate cameras at one tick count as temporal evidence.
        votes = {}
        for name,cloud in clouds.items():
            local = (cloud-t) @ r - self.anchor
            local = local[np.isfinite(local).all(axis=1)]
            local = local[np.linalg.norm(local,axis=1)<.15]
            for point in sample(local):
                key = self.key(point)
                total,n,bits = votes.get(key,(0,0,0))
                votes[key] = (total+point,n+1,bits|self.cameras.get(name,0))
        previous = self.pending
        self.pending = {}
        for key,(total,n,bits) in votes.items():
            point = total/n
            cell = self.cells.get(key)
            if cell is None:
                if len(self.cells)>=self.capacity:
                    continue
                cell = previous.get(key)
                if cell is None or tick-cell[2]>3:
                    self.pending[key] = (point,1,tick,bits)
                    continue
            old,count,_,sources = cell
            self.cells[key] = (old+(point-old)/(count+1),count+1,tick,sources|bits)

    def save(self,path):
        data = list(self.cells.values())
        np.savez_compressed(path,anchor=self.anchor,tick=self.tick,seed_count=self.seed_count,
                            local_xyz=np.array([x[0] for x in data]).reshape(-1,3),
                            evidence=np.array([x[1:] for x in data],dtype=int).reshape(-1,3))

    @classmethod
    def load(cls,path):
        with np.load(path,allow_pickle=False) as data:
            obj = cls(data['anchor'],np.empty((0,3)),int(data['tick']))
            obj.seed_count = int(data['seed_count'])
            for point,stats in zip(data['local_xyz'],data['evidence'],strict=True):
                obj.cells[obj.key(point)] = (point,*map(int,stats))
            return obj


class MapTrack(PoseTrack):
    learn = True

    def __init__(self,tick,head,xy,table_z=.765):
        super().__init__(tick,head,xy,table_z)
        self.model = ObjectMap(self.anchor,self.reference,tick)
        self.last_fit = tick

    def register(self,observed):
        # Keep the original patch as a fallback. For partial visibility match
        # the current cloud into the accumulated model in the inverse direction.
        base = super().register(observed)
        points = self.model.points()
        r,t = self.rotation,self.translation
        inverse = align(observed,points,r.T,-r.T@t)
        candidates = []
        if base is not None:
            candidates.append(('seed',base))
        if inverse is not None:
            err,q,b = inverse
            candidates.append(('map',(err,q.T,-q.T@b)))
        self.method = None
        best = None
        tree = cKDTree(points)
        for method,fit in candidates:
            residual,rot,shift = fit
            distance = tree.query((observed-shift)@rot)[0]
            angle = Rotation.from_matrix(rot@r.T).magnitude()
            if angle>.65 and self.tick-self.last_fit<=2:
                continue
            cost = np.minimum(distance,.015).mean()+.2*residual+.003*angle
            if best is None or cost<best:
                best,self.method,chosen = cost,method,fit
        return chosen if best is not None else None

    def update(self,tick,views):
        row = super().update(tick,views)
        if row['pose'] is not None:
            self.last_fit = tick
            row['pose']['method'] = self.method
            # Current evidence can change only subsequent predictions.
            if self.learn and row['pose']['residual_mm'] <= 5 and len(self.sources)>=2:
                self.model.integrate(tick,self.clouds,self.rotation,self.translation)
        row['voxels'] = len(self.model.cells)
        return row
