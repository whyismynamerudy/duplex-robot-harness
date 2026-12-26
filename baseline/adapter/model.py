"""XPolicyLab control connection. RUA runs inside the simulation client."""
from XPolicyLab.model_template import ModelTemplate
class Model(ModelTemplate):
    def __init__(self,deploy_cfg):
        super().__init__()
    def reset(self):
        return None
