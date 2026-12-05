"""
    .. module:: ccai.testbase.origins.resourceorigin
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Module for resourceorigin.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""



__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []



from typing import Callable, Dict, Optional, Type

import inspect

from ccai.testbase.constraints import ConstraintsCatalog, ConstraintsOrigin
from ccai.testbase.sources.sourcebase import SourceBase
from ccai.testbase.resourcelifespan import ResourceLifespan

constraints_catalog = ConstraintsCatalog()

class ResourceOrigin:
    """
        Describes the origin of a resource provider in the injection tree.
    """

    def __init__(self, originating_scope: str, identifier: str, life_span: ResourceLifespan,
                 source: Optional[SourceBase] = None, implied: bool = False,
                 constraints: Optional[Dict] = None):
        self._originating_scope = originating_scope
        self._identifier = identifier
        self._life_span = life_span
        self._source = source
        self._implied = implied

        self._constraints_key = None
        if constraints is not None:
            self._constraints_key = constraints_catalog.add_constraints(ConstraintsOrigin.SITE_PARAMETER, originating_scope, identifier, constraints)
        return

    @property
    def constraints_key(self) -> str:
        return self._constraints_key

    @property
    def identifier(self) -> str:
        return self._identifier

    @property
    def implied(self) -> bool:
        return self._implied

    @property
    def life_span(self) -> ResourceLifespan:
        return self._life_span

    @property
    def originating_scope(self) -> str:
        return self._originating_scope

    @property
    def source_function(self) -> Callable:
        return self._source.source_function

    @property
    def source_function_name(self) -> str:
        return self._source.source_function.__name__

    @property
    def source_signature(self) -> inspect.Signature:
        return self._source.source_signature

    @property
    def source_id(self) -> str:
        idstr = self._source.source_id
        return idstr

    @property
    def source_module_name(self) -> str:
        return self._source.module_name

    @property
    def source_resource_type(self) -> Type:
        return self._source.resource_type

    def describe_source(self):
        descstr = self.source_id
        cval = self.constraints_key
        if cval is not None:
            descstr += " constraints={}".format(repr(cval))
        return descstr

    def generate_call(self, constraints: Optional[dict] = None, call_name: Optional[str] = None):
        """
            Generates the source code of the call to the factory function.

            :param constraints: The constraints passed to the factory, if any.
            :param call_name: The name the factory is imported under in the generated code,
                the factory function name when not given.

            :returns: The call expression as a string.
        """
        call_arg_str = ""

        call_args = [param for param in self.source_signature.parameters]
        if constraints is None and "constraints" in call_args:
            call_args.remove("constraints")

        if len(call_args) > 0:
            call_arg_str = ", ".join(call_args)

        if call_name is None:
            call_name = self._source.source_function.__name__

        call_str = "{}({})".format(call_name, call_arg_str)
        
        return call_str