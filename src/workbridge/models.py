from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)

class Transition(Model):
    from_state: str = Field(alias='from', min_length=1, max_length=120)
    to: str = Field(min_length=1, max_length=120)

class Rule(Model):
    rule_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    kind: Literal['transition','permission','validation','plugin']
    resource: str = Field(min_length=1, max_length=120)
    action: str = Field(min_length=1, max_length=120)
    critical: bool = True
    transition: Transition | None = None
    guard: dict[str, Any] | None = None
    validator: dict[str, Any] | None = None
    effects: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    source_ref: str = Field(min_length=1, max_length=200)
    support: Literal['supported','unknown','unsupported'] = 'supported'
    reason: str = Field(default='', max_length=300)

class Snapshot(Model):
    schema_version: Literal['1.0'] = '1.0'
    platform: Literal['jira-dc','openproject']
    version: str = Field(min_length=1, max_length=80)
    scope: str = Field(min_length=1, max_length=120)
    complete: bool
    provenance: Literal['synthetic','authorized-export','inventory-only']
    roles: list[str] = Field(max_length=64)
    states: list[str] = Field(default_factory=list, max_length=200)
    rules: list[Rule] = Field(max_length=1000)
    @model_validator(mode='after')
    def unique(self):
        for seq in (self.roles,self.states,[r.rule_id for r in self.rules]):
            if len(seq)!=len(set(seq)) or any(not x or len(x)>200 for x in seq):
                raise ValueError('Duplicate, empty or oversized logical ID')
        return self

class Mapping(Model):
    rules: dict[str,str] = Field(default_factory=dict, max_length=1000)
    roles: dict[str,str] = Field(default_factory=dict, max_length=64)
    states: dict[str,str] = Field(default_factory=dict, max_length=200)
    reviewed: bool = False
    importer: str = Field(default='manual logical mapping', max_length=200)
    @model_validator(mode='after')
    def one_to_one(self):
        for group in (self.rules,self.roles,self.states):
            if len(set(group.values())) != len(group):
                raise ValueError('Ambiguous mapping: mappings must be one-to-one')
            if any(not a or not b or len(a)>200 or len(b)>200 for a,b in group.items()):
                raise ValueError('Invalid mapping ID')
        return self

class ExceptionRecord(Model):
    approver: str = Field(min_length=1,max_length=120)
    justification: str = Field(min_length=1,max_length=500)
    expires: str

class Policy(Model):
    exceptions: dict[str,ExceptionRecord] = Field(default_factory=dict,max_length=1000)
