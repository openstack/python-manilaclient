#   Copyright 2019 Red Hat Inc. All rights reserved.
#
#   Licensed under the Apache License, Version 2.0 (the "License"); you may
#   not use this file except in compliance with the License. You may obtain
#   a copy of the License at
#
#        http://www.apache.org/licenses/LICENSE-2.0
#
#   Unless required by applicable law or agreed to in writing, software
#   distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#   WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#   License for the specific language governing permissions and limitations
#   under the License.
#

import ddt
from unittest import mock
import uuid

from openstackclient.tests.unit.identity.v3 import fakes as identity_fakes
from osc_lib import exceptions as osc_exceptions
from osc_lib import utils as oscutils

from manilaclient import api_versions
from manilaclient.api_versions import MAX_VERSION
from manilaclient.common.apiclient import exceptions
from manilaclient.common import cliutils
from manilaclient.osc.v2 import share as osc_shares
from manilaclient.tests.unit.osc import osc_fakes
from manilaclient.tests.unit.osc import osc_utils
from manilaclient.tests.unit.osc.v2 import fakes as manila_fakes


class TestShare(manila_fakes.TestShare):
    def setUp(self):
        super().setUp()
        self.shares_mock = self.app.client_manager.share.shares
        self.shares_mock.reset_mock()

        self.export_locations_mock = (
            self.app.client_manager.share.share_export_locations
        )
        self.export_locations_mock.reset_mock()

        self.projects_mock = self.app.client_manager.identity.projects
        self.projects_mock.reset_mock()

        self.users_mock = self.app.client_manager.identity.users
        self.users_mock.reset_mock()

        self.snapshots_mock = self.app.client_manager.share.share_snapshots
        self.snapshots_mock.reset_mock()

        self.share_types_mock = self.app.client_manager.share.share_types
        self.share_types_mock.reset_mock()

        self.share_networks_mock = self.app.client_manager.share.share_networks
        self.share_networks_mock.reset_mock()

        self.app.client_manager.share.api_version = api_versions.APIVersion(
            MAX_VERSION
        )

    def setup_shares_mock(self, count):
        shares = manila_fakes.FakeShare.create_shares(count=count)

        self.shares_mock.get = manila_fakes.FakeShare.get_shares(shares, 0)
        return shares

    def setup_share_groups_mock(self):
        self.share_group_mock = self.app.client_manager.share.share_groups
        self.share_group_mock.reset_mock()

        share_group = manila_fakes.FakeShareGroup.create_one_share_group()
        self.share_group_mock.get = mock.Mock(return_value=share_group)
        return share_group


@ddt.ddt
class TestShareCreate(TestShare):
    def setUp(self):
        super().setUp()

        self.new_share = manila_fakes.FakeShare.create_one_share(
            attrs={'status': 'available'}
        )
        self.shares_mock.create.return_value = self.new_share

        self.shares_mock.get.return_value = self.new_share
        self.share_snapshot = (
            manila_fakes.FakeShareSnapshot.create_one_snapshot()
        )
        self.snapshots_mock.get.return_value = self.share_snapshot
        self.share_type = manila_fakes.FakeShareType.create_one_sharetype()
        self.share_types_mock.get.return_value = self.share_type

        # Get the command object to test
        self.cmd = osc_shares.CreateShare(self.app, None)

        self.datalist = tuple(self.new_share._info.values())
        self.columns = tuple(self.new_share._info.keys())

    def test_share_create_required_args(self):
        """Verifies required arguments."""

        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('share_type', self.share_type.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        columns, data = self.cmd.take_action(parsed_args)

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=self.share_type.id,
            size=self.new_share.size,
            snapshot_id=None,
            scheduler_hints={},
            mount_point_name=None,
            encryption_key_ref=None,
        )

        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_create_missing_required_arg(self):
        """Verifies missing required arguments."""

        arglist = [
            self.new_share.share_proto,
        ]
        verifylist = [('share_proto', self.new_share.share_proto)]
        self.assertRaises(
            osc_utils.ParserException,
            self.check_parser,
            self.cmd,
            arglist,
            verifylist,
        )

    def test_share_create_metadata(self):
        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
            '--property',
            'Manila=zorilla',
            '--property',
            'Zorilla=manila',
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('share_type', self.share_type.id),
            ('property', {'Manila': 'zorilla', 'Zorilla': 'manila'}),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        columns, data = self.cmd.take_action(parsed_args)

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={'Manila': 'zorilla', 'Zorilla': 'manila'},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=self.share_type.id,
            size=self.new_share.size,
            snapshot_id=None,
            scheduler_hints={},
            mount_point_name=None,
            encryption_key_ref=None,
        )

        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_create_scheduler_hints(self):
        """Verifies scheduler hints are parsed correctly."""
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.65"
        )

        shares = self.setup_shares_mock(count=2)
        share1_name = shares[0].name
        share2_name = shares[1].name

        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
            '--scheduler-hint',
            (f'same_host={share1_name}'),
            '--scheduler-hint',
            (f'different_host={share2_name}'),
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('share_type', self.share_type.id),
            (
                'scheduler_hint',
                {'same_host': share1_name, 'different_host': share2_name},
            ),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        columns, data = self.cmd.take_action(parsed_args)

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=self.share_type.id,
            size=self.new_share.size,
            snapshot_id=None,
            scheduler_hints={
                'same_host': shares[0].id,
                'different_host': shares[1].id,
            },
            mount_point_name=None,
            encryption_key_ref=None,
        )

        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_create_mount_point_name(self):
        """Verifies that the mount point name has been passed correctly."""
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.84"
        )

        mount_point_name = "fake_mp"

        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
            '--mount-point-name',
            mount_point_name,
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('mount_point_name', mount_point_name),
            ('share_type', self.share_type.id),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        columns, data = self.cmd.take_action(parsed_args)

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=self.share_type.id,
            size=self.new_share.size,
            snapshot_id=None,
            scheduler_hints={},
            mount_point_name='fake_mp',
            encryption_key_ref=None,
        )

        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_create_encryption_key_ref(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.90"
        )

        encryption_key_ref = 'fake_ekr'

        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
            '--encryption-key-ref',
            encryption_key_ref,
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('encryption_key_ref', encryption_key_ref),
            ('share_type', self.share_type.id),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        columns, data = self.cmd.take_action(parsed_args)

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=self.share_type.id,
            size=self.new_share.size,
            snapshot_id=None,
            scheduler_hints={},
            mount_point_name=None,
            encryption_key_ref=encryption_key_ref,
        )

        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_create_with_snapshot(self):
        """Verifies create share from snapshot."""

        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--snapshot-id',
            self.share_snapshot.id,
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('snapshot_id', self.share_snapshot.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch(
            'manilaclient.common.apiclient.utils.find_resource',
            mock.Mock(return_value=self.share_snapshot),
        ):
            columns, data = self.cmd.take_action(parsed_args)

            osc_shares.apiutils.find_resource.assert_called_once_with(
                mock.ANY, self.share_snapshot.id
            )

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=None,
            size=self.new_share.size,
            snapshot_id=self.share_snapshot.id,
            scheduler_hints={},
            mount_point_name=None,
            encryption_key_ref=None,
        )
        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_create_wait(self):
        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
            '--wait',
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('share_type', self.share_type.id),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        columns, data = self.cmd.take_action(parsed_args)

        self.shares_mock.create.assert_called_with(
            availability_zone=None,
            description=None,
            is_public=False,
            metadata={},
            name=None,
            share_group_id=None,
            share_network=None,
            share_proto=self.new_share.share_proto,
            share_type=self.share_type.id,
            size=self.new_share.size,
            snapshot_id=None,
            scheduler_hints={},
            mount_point_name=None,
            encryption_key_ref=None,
        )

        self.shares_mock.get.assert_called_with(self.new_share.id)
        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    @mock.patch('manilaclient.osc.v2.share.LOG')
    def test_share_create_wait_error(self, mock_logger):
        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
            '--wait',
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('share_type', self.share_type.id),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_status', return_value=False):
            columns, data = self.cmd.take_action(parsed_args)

            self.shares_mock.create.assert_called_with(
                availability_zone=None,
                description=None,
                is_public=False,
                metadata={},
                name=None,
                share_group_id=None,
                share_network=None,
                share_proto=self.new_share.share_proto,
                share_type=self.share_type.id,
                size=self.new_share.size,
                snapshot_id=None,
                scheduler_hints={},
                mount_point_name=None,
                encryption_key_ref=None,
            )

            mock_logger.error.assert_called_with(
                "ERROR: Share is in error state."
            )

            self.shares_mock.get.assert_called_with(self.new_share.id)
            self.assertCountEqual(self.columns, columns)
            self.assertCountEqual(self.datalist, data)

    def test_create_share_with_no_existing_share_type(self):
        arglist = [
            self.new_share.share_proto,
            str(self.new_share.size),
        ]
        verifylist = [
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.share_types_mock.get.side_effect = osc_exceptions.CommandError()

        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )
        self.share_types_mock.get.assert_called_once_with(share_type='default')

    @ddt.data('None', 'NONE', 'none')
    def test_create_share_with_the_name_none(self, name):
        arglist = [
            '--name',
            name,
            self.new_share.share_proto,
            str(self.new_share.size),
            '--share-type',
            self.share_type.id,
        ]
        verifylist = [
            ('name', name),
            ('share_proto', self.new_share.share_proto),
            ('size', self.new_share.size),
            ('share_type', self.share_type.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.assertRaises(
            exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestShareDelete(TestShare):
    def setUp(self):
        super().setUp()

        self.shares_mock.delete = mock.Mock()
        self.shares_mock.delete.return_value = None

        # Get the command object to test
        self.cmd = osc_shares.DeleteShare(self.app, None)

    def test_share_delete_one(self):
        shares = self.setup_shares_mock(count=1)

        arglist = [shares[0].name]
        verifylist = [
            ("force", False),
            ("share_group", None),
            ('shares', [shares[0].name]),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)
        self.shares_mock.delete.assert_called_with(shares[0], None)
        self.shares_mock.soft_delete.assert_not_called()
        self.shares_mock.force_delete.assert_not_called()
        self.assertIsNone(result)

    def test_share_delete_many(self):
        shares = self.setup_shares_mock(count=3)

        arglist = [v.id for v in shares]
        verifylist = [
            ("force", False),
            ("share_group", None),
            ('shares', arglist),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)

        calls = [mock.call(s, None) for s in shares]
        self.shares_mock.delete.assert_has_calls(calls)
        self.assertIsNone(result)

    def test_share_delete_with_share_group(self):
        shares = self.setup_shares_mock(count=1)
        share_group = self.setup_share_groups_mock()

        arglist = [shares[0].name, '--share-group', share_group['id']]
        verifylist = [
            ("share_group", share_group['id']),
            ('shares', [shares[0].name]),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)
        self.shares_mock.delete.assert_called_with(
            shares[0], share_group['id']
        )
        self.assertIsNone(result)

    def test_share_delete_with_force(self):
        shares = self.setup_shares_mock(count=1)

        arglist = [
            '--force',
            shares[0].name,
        ]
        verifylist = [
            ('force', True),
            ("share_group", None),
            ('shares', [shares[0].name]),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)

        self.shares_mock.force_delete.assert_called_once_with(shares[0])
        self.shares_mock.delete.assert_not_called()
        self.shares_mock.soft_delete.assert_not_called()
        self.assertIsNone(result)

    def test_share_delete_with_soft(self):
        shares = self.setup_shares_mock(count=1)

        arglist = [
            '--soft',
            shares[0].name,
        ]
        verifylist = [
            ('soft', True),
            ("share_group", None),
            ('shares', [shares[0].name]),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)

        self.shares_mock.soft_delete.assert_called_once_with(shares[0])
        self.shares_mock.delete.assert_not_called()
        self.shares_mock.force_delete.assert_not_called()
        self.assertIsNone(result)

    def test_share_delete_wrong_name(self):
        shares = self.setup_shares_mock(count=1)

        arglist = [shares[0].name + '-wrong-name']
        verifylist = [
            ("force", False),
            ("share_group", None),
            ('shares', [shares[0].name + '-wrong-name']),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)

        self.assertIsNone(result)

        self.shares_mock.delete.side_effect = exceptions.CommandError()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_delete_no_name(self):
        # self.setup_shares_mock(count=1)

        arglist = []
        verifylist = [("force", False), ("share_group", None), ('shares', '')]

        self.assertRaises(
            osc_utils.ParserException,
            self.check_parser,
            self.cmd,
            arglist,
            verifylist,
        )

    def test_share_delete_wait(self):
        shares = self.setup_shares_mock(count=1)

        arglist = [shares[0].name, '--wait']
        verifylist = [
            ("force", False),
            ("share_group", None),
            ('shares', [shares[0].name]),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_delete', return_value=True):
            result = self.cmd.take_action(parsed_args)
            self.shares_mock.delete.assert_called_with(shares[0], None)
            self.shares_mock.get.assert_called_with(shares[0].name)
            self.assertIsNone(result)

    def test_share_delete_wait_error(self):
        shares = self.setup_shares_mock(count=1)

        arglist = [shares[0].name, '--wait']
        verifylist = [
            ("force", False),
            ("share_group", None),
            ('shares', [shares[0].name]),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_delete', return_value=False):
            self.assertRaises(
                osc_exceptions.CommandError, self.cmd.take_action, parsed_args
            )


class TestShareList(TestShare):
    project = identity_fakes.FakeProject.create_one_project()
    user = identity_fakes.FakeUser.create_one_user()

    columns = [
        'ID',
        'Name',
        'Size',
        'Share Proto',
        'Status',
        'Is Public',
        'Share Type Name',
        'Host',
        'Availability Zone',
    ]

    def setUp(self):
        super().setUp()

        self.new_share = manila_fakes.FakeShare.create_one_share()
        self.shares_mock.list.return_value = [self.new_share]

        self.users_mock.get.return_value = self.user

        self.projects_mock.get.return_value = self.project

        # Get the command object to test
        self.cmd = osc_shares.ListShare(self.app, None)

    def _get_data(self):
        data = (
            (
                self.new_share.id,
                self.new_share.name,
                self.new_share.size,
                self.new_share.share_proto,
                self.new_share.status,
                self.new_share.is_public,
                self.new_share.share_type_name,
                self.new_share.host,
                self.new_share.availability_zone,
            ),
        )
        return data

    def _get_search_opts(self):
        search_opts = {
            'all_tenants': False,
            'is_public': False,
            'metadata': {},
            'extra_specs': {},
            'limit': None,
            'name': None,
            'status': None,
            'host': None,
            'share_server_id': None,
            'share_network_id': None,
            'share_type_id': None,
            'snapshot_id': None,
            'share_group_id': None,
            'project_id': None,
            'user_id': None,
            'offset': None,
            'is_soft_deleted': False,
            'export_location': None,
            'name~': None,
            'description~': None,
            'encryption_key_ref': None,
            'availability_zone': None,
        }
        return search_opts

    def test_share_list_no_options(self):
        arglist = []
        verifylist = [
            ('long', False),
            ('all_projects', False),
            ('name', None),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_project(self):
        arglist = [
            '--project',
            self.project.name,
        ]
        verifylist = [
            ('project', self.project.name),
            ('long', False),
            ('all_projects', False),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['project_id'] = self.project.id
        search_opts['all_tenants'] = True

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_project_domain(self):
        arglist = [
            '--project',
            self.project.name,
            '--project-domain',
            self.project.domain_id,
        ]
        verifylist = [
            ('project', self.project.name),
            ('project_domain', self.project.domain_id),
            ('long', False),
            ('all_projects', False),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['project_id'] = self.project.id
        search_opts['all_tenants'] = True

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_user(self):
        arglist = [
            '--user',
            self.user.name,
        ]
        verifylist = [
            ('user', self.user.name),
            ('long', False),
            ('all_projects', False),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['user_id'] = self.user.id

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )
        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_user_domain(self):
        arglist = [
            '--user',
            self.user.name,
            '--user-domain',
            self.user.domain_id,
        ]
        verifylist = [
            ('user', self.user.name),
            ('user_domain', self.user.domain_id),
            ('long', False),
            ('all_projects', False),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['user_id'] = self.user.id

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_name(self):
        arglist = [
            '--name',
            self.new_share.name,
        ]
        verifylist = [
            ('long', False),
            ('all_projects', False),
            ('name', self.new_share.name),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['name'] = self.new_share.name

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_status(self):
        arglist = [
            '--status',
            self.new_share.status,
        ]
        verifylist = [
            ('long', False),
            ('all_projects', False),
            ('name', None),
            ('status', self.new_share.status),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['status'] = self.new_share.status

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_all_tenants(self):
        arglist = [
            '--all-projects',
        ]
        verifylist = [
            ('long', False),
            ('all_projects', True),
            ('name', None),
            ('status', None),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['all_tenants'] = True

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_long(self):
        arglist = [
            '--long',
        ]
        verifylist = [
            ('long', True),
            ('all_projects', False),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        collist = [
            'ID',
            'Name',
            'Size',
            'Share Protocol',
            'Status',
            'Is Public',
            'Share Type Name',
            'Availability Zone',
            'Description',
            'Share Network ID',
            'Share Server ID',
            'Share Type',
            'Share Group ID',
            'Host',
            'User ID',
            'Project ID',
            'Access Rules Status',
            'Source Snapshot ID',
            'Supports Creating Snapshots',
            'Supports Cloning Snapshots',
            'Supports Mounting snapshots',
            'Supports Reverting to Snapshot',
            'Migration Task Status',
            'Source Share Group Snapshot Member ID',
            'Replication Type',
            'Has Replicas',
            'Created At',
            'Properties',
            'Encryption Key Ref',
        ]
        self.assertEqual(collist, cmd_columns)

        data = (
            (
                self.new_share.id,
                self.new_share.name,
                self.new_share.size,
                self.new_share.share_proto,
                self.new_share.status,
                self.new_share.is_public,
                self.new_share.share_type_name,
                self.new_share.availability_zone,
                self.new_share.description,
                self.new_share.share_network_id,
                self.new_share.share_server_id,
                self.new_share.share_type,
                self.new_share.share_group_id,
                self.new_share.host,
                self.new_share.user_id,
                self.new_share.project_id,
                self.new_share.access_rules_status,
                self.new_share.snapshot_id,
                self.new_share.snapshot_support,
                self.new_share.create_share_from_snapshot_support,
                self.new_share.mount_snapshot_support,
                self.new_share.revert_to_snapshot_support,
                self.new_share.task_state,
                self.new_share.source_share_group_snapshot_member_id,
                self.new_share.replication_type,
                self.new_share.has_replicas,
                self.new_share.created_at,
                self.new_share.metadata,
                self.new_share.encryption_key_ref,
            ),
        )

        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_with_marker_and_limit(self):
        arglist = [
            "--marker",
            self.new_share.id,
            "--limit",
            "2",
        ]
        verifylist = [
            ('long', False),
            ('all_projects', False),
            ('name', None),
            ('status', None),
            ('marker', self.new_share.id),
            ('limit', 2),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        self.assertEqual(self.columns, cmd_columns)

        search_opts = self._get_search_opts()

        search_opts['limit'] = 2
        search_opts['offset'] = self.new_share.id

        data = self._get_data()

        self.shares_mock.list.assert_called_once_with(search_opts=search_opts)
        self.assertEqual(data, tuple(cmd_data))

    def test_share_list_negative_limit(self):
        arglist = [
            "--limit",
            "-2",
        ]
        verifylist = [
            ("limit", -2),
        ]
        self.assertRaises(
            osc_utils.ParserException,
            self.check_parser,
            self.cmd,
            arglist,
            verifylist,
        )

    def test_share_list_name_description_filter(self):
        arglist = [
            '--name~',
            self.new_share.name,
            '--description~',
            self.new_share.description,
        ]

        verifylist = [
            ('name~', self.new_share.name),
            ('description~', self.new_share.description),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()

        search_opts['name~'] = self.new_share.name
        search_opts['description~'] = self.new_share.description

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_list_share_soft_deleted_api_version_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.60"
        )
        arglist = [
            '--soft-deleted',
        ]
        verifylist = [
            ('soft_deleted', True),
        ]

        search_opts = self._get_search_opts()
        search_opts['is_soft_deleted'] = True

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_list_share_encryption_key_ref_api_version_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.89"
        )
        arglist = [
            '--encryption-key-ref',
            'fake',
        ]
        verifylist = [
            ('encryption_key_ref', 'fake'),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_list_availability_zone(self):
        arglist = [
            '--availability-zone',
            'nova',
        ]
        verifylist = [
            ('availability_zone', 'nova'),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        cmd_columns, cmd_data = self.cmd.take_action(parsed_args)

        search_opts = self._get_search_opts()
        search_opts['availability_zone'] = 'nova'

        self.shares_mock.list.assert_called_once_with(
            search_opts=search_opts,
        )

        self.assertEqual(self.columns, cmd_columns)

        data = self._get_data()

        self.assertEqual(data, tuple(cmd_data))

    def test_list_share_availability_zone_api_version_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.96"
        )
        arglist = [
            '--availability-zone',
            'nova',
        ]
        verifylist = [
            ('availability_zone', 'nova'),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_list_share_api_version_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.35"
        )

        arglist = [
            '--name~',
            'Name',
            '--description~',
            'Description',
        ]
        verifylist = [
            ('name~', 'Name'),
            ('description~', 'Description'),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestShareShow(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share()
        self.shares_mock.get.return_value = self._share

        self._export_location = (
            manila_fakes.FakeShareExportLocation.create_one_export_location()
        )

        # Get the command object to test
        self.cmd = osc_shares.ShowShare(self.app, None)

    def test_share_show(self):
        arglist = [self._share.id]
        verifylist = [("share", self._share.id)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        cliutils.convert_dict_list_to_string = mock.Mock()
        cliutils.convert_dict_list_to_string.return_value = dict(
            self._export_location
        )
        columns, data = self.cmd.take_action(parsed_args)
        self.shares_mock.get.assert_called_with(self._share.id)

        self.assertEqual(
            sorted(manila_fakes.FakeShare.get_share_columns(self._share)),
            sorted(columns),
        )

        self.assertCountEqual(
            manila_fakes.FakeShare.get_share_data(self._share), data
        )


class TestShareSet(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            methods={
                "reset_state": None,
                "reset_task_state": None,
                "set_metadata": None,
            }
        )
        self.shares_mock.get.return_value = self._share

        # Get the command object to test
        self.cmd = osc_shares.SetShare(self.app, None)

    def test_share_set_property(self):
        arglist = [
            '--property',
            'Zorilla=manila',
            self._share.id,
        ]
        verifylist = [
            ('property', {'Zorilla': 'manila'}),
            ('share', self._share.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self._share.set_metadata.assert_called_with({'Zorilla': 'manila'})

    def test_share_set_name(self):
        new_name = uuid.uuid4().hex
        arglist = [
            '--name',
            new_name,
            self._share.id,
        ]
        verifylist = [('name', new_name), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self.shares_mock.update.assert_called_with(
            self._share.id, display_name=parsed_args.name
        )

    def test_share_set_description(self):
        new_description = uuid.uuid4().hex
        arglist = [
            '--description',
            new_description,
            self._share.id,
        ]
        verifylist = [
            ('description', new_description),
            ('share', self._share.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self.shares_mock.update.assert_called_with(
            self._share.id, display_description=parsed_args.description
        )

    def test_share_set_visibility(self):
        arglist = [
            '--public',
            'true',
            self._share.id,
        ]
        verifylist = [('public', 'true'), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self.shares_mock.update.assert_called_with(
            self._share.id, is_public='true'
        )

    def test_share_set_visibility_exception(self):
        arglist = [
            '--public',
            'not_a_boolean_value',
            self._share.id,
        ]
        verifylist = [
            ('public', 'not_a_boolean_value'),
            ('share', self._share.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self.shares_mock.update.assert_called_with(
            self._share.id, is_public='not_a_boolean_value'
        )

        # '--public' takes only boolean value, would raise a BadRequest
        self.shares_mock.update.side_effect = exceptions.BadRequest()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_set_property_exception(self):
        arglist = [
            '--property',
            'key=',
            self._share.id,
        ]
        verifylist = [('property', {'key': ''}), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self._share.set_metadata.assert_called_with({'key': ''})

        # '--property' takes key=value arguments
        # missing a value would raise a BadRequest
        self._share.set_metadata.side_effect = exceptions.BadRequest
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_set_status(self):
        new_status = 'available'
        arglist = [self._share.id, '--status', new_status]
        verifylist = [('share', self._share.id), ('status', new_status)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)
        self._share.reset_state.assert_called_with(new_status)
        self.assertIsNone(result)

    def test_share_set_status_exception(self):
        new_status = 'available'
        arglist = [self._share.id, '--status', new_status]
        verifylist = [('share', self._share.id), ('status', new_status)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self._share.reset_state.side_effect = Exception()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_set_task_state(self):
        new_task_state = 'migration_starting'
        arglist = [self._share.id, '--task-state', new_task_state]
        verifylist = [
            ('share', self._share.id),
            ('task_state', new_task_state),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.reset_task_state.assert_called_with(new_task_state)
        self.assertIsNone(result)

    def test_share_set_task_state_none(self):
        arglist = [self._share.id, '--task-state']
        verifylist = [('share', self._share.id), ('task_state', None)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.reset_task_state.assert_called_with(None)
        self.assertIsNone(result)

    def test_share_set_task_state_string_none(self):
        arglist = [self._share.id, '--task-state', 'None']
        verifylist = [('share', self._share.id), ('task_state', 'None')]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.reset_task_state.assert_called_with(None)
        self.assertIsNone(result)

    def test_share_set_property_does_not_reset_task_state(self):
        arglist = [
            '--property',
            'Zorilla=manila',
            self._share.id,
        ]
        verifylist = [
            ('property', {'Zorilla': 'manila'}),
            ('share', self._share.id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self._share.set_metadata.assert_called_with({'Zorilla': 'manila'})
        self._share.reset_task_state.assert_not_called()


class TestShareUnset(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            methods={"delete_metadata": None}
        )
        self.shares_mock.get.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.UnsetShare(self.app, None)

    def test_share_unset_property(self):
        arglist = [
            '--property',
            'Manila',
            self._share.id,
        ]
        verifylist = [('property', ['Manila']), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self._share.delete_metadata.assert_called_with(parsed_args.property)

    def test_share_unset_name(self):
        arglist = [
            '--name',
            self._share.id,
        ]
        verifylist = [('name', True), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self.shares_mock.update.assert_called_with(
            self._share.id, display_name=None
        )

    def test_share_unset_description(self):
        arglist = [
            '--description',
            self._share.id,
        ]
        verifylist = [('description', True), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self.shares_mock.update.assert_called_with(
            self._share.id, display_description=None
        )

    def test_share_unset_name_exception(self):
        arglist = [
            '--name',
            self._share.id,
        ]
        verifylist = [('name', True), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.shares_mock.update.side_effect = exceptions.BadRequest()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_unset_property_exception(self):
        arglist = [
            '--property',
            'Manila',
            self._share.id,
        ]
        verifylist = [('property', ['Manila']), ('share', self._share.id)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.cmd.take_action(parsed_args)
        self._share.delete_metadata.assert_called_with(parsed_args.property)

        # 404 Not Found would be raised, if property 'Manila' doesn't exist
        self._share.delete_metadata.side_effect = exceptions.NotFound
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestResizeShare(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={'size': 2, 'status': 'available'}
        )
        self.shares_mock.get.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.ResizeShare(self.app, None)

    def test_share_shrink(self):
        arglist = [self._share.id, '1']
        verifylist = [('share', self._share.id), ('new_size', 1)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)
        self.shares_mock.shrink.assert_called_with(self._share, 1)

    def test_share_shrink_exception(self):
        arglist = [self._share.id, '1']
        verifylist = [('share', self._share.id), ('new_size', 1)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.shares_mock.shrink.side_effect = Exception()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_extend(self):
        arglist = [self._share.id, '3']
        verifylist = [('share', self._share.id), ('new_size', 3)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)
        self.shares_mock.extend.assert_called_with(self._share, 3)

    def test_share_extend_exception(self):
        arglist = [self._share.id, '3']
        verifylist = [('share', self._share.id), ('new_size', 3)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.shares_mock.extend.side_effect = Exception()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_resize_already_required_size(self):
        arglist = [self._share.id, '2']
        verifylist = [('share', self._share.id), ('new_size', 2)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_missing_args(self):
        arglist = [self._share.id]
        verifylist = [('share', self._share.id)]

        self.assertRaises(
            osc_utils.ParserException,
            self.check_parser,
            self.cmd,
            arglist,
            verifylist,
        )

    def test_share_resize_wait(self):
        arglist = [self._share.id, '3', '--wait']
        verifylist = [
            ('share', self._share.id),
            ('new_size', 3),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)
        self.shares_mock.extend.assert_called_with(self._share, 3)
        self.shares_mock.get.assert_called_with(self._share.id)

    def test_share_resize_wait_error(self):
        arglist = [self._share.id, '3', '--wait']
        verifylist = [
            ('share', self._share.id),
            ('new_size', 3),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_status', return_value=False):
            self.assertRaises(
                osc_exceptions.CommandError, self.cmd.take_action, parsed_args
            )


class TestAdoptShare(TestShare):
    def setUp(self):
        super().setUp()

        self._share_type = manila_fakes.FakeShareType.create_one_sharetype()
        self.share_types_mock.get.return_value = self._share_type

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={
                'status': 'available',
                'share_type': self._share_type.id,
                'share_server_id': 'server-id' + uuid.uuid4().hex,
            }
        )
        self.shares_mock.get.return_value = self._share

        self.shares_mock.manage.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.AdoptShare(self.app, None)

        self.datalist = tuple(self._share._info.values())
        self.columns = tuple(self._share._info.keys())

    def test_share_adopt_missing_args(self):
        arglist = []
        verifylist = []

        self.assertRaises(
            osc_utils.ParserException,
            self.check_parser,
            self.cmd,
            arglist,
            verifylist,
        )

    def test_share_adopt_required_args(self):
        arglist = ['some.host@driver#pool', 'NFS', '10.0.0.1:/example_path']
        verifylist = [
            ('service_host', 'some.host@driver#pool'),
            ('protocol', 'NFS'),
            ('export_path', '10.0.0.1:/example_path'),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        columns, data = self.cmd.take_action(parsed_args)
        self.shares_mock.manage.assert_called_with(
            description=None,
            export_path='10.0.0.1:/example_path',
            name=None,
            protocol='NFS',
            service_host='some.host@driver#pool',
        )
        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    def test_share_adopt(self):
        arglist = [
            'some.host@driver#pool',
            'NFS',
            '10.0.0.1:/example_path',
            '--name',
            self._share.id,
            '--description',
            self._share.description,
            '--share-type',
            self._share.share_type,
            '--driver-options',
            'key1=value1',
            'key2=value2',
            '--wait',
            '--public',
            '--share-server-id',
            self._share.share_server_id,
        ]
        verifylist = [
            ('service_host', 'some.host@driver#pool'),
            ('protocol', 'NFS'),
            ('export_path', '10.0.0.1:/example_path'),
            ('name', self._share.id),
            ('description', self._share.description),
            ('share_type', self._share_type.id),
            ('driver_options', ['key1=value1', 'key2=value2']),
            ('wait', True),
            ('public', True),
            ('share_server_id', self._share.share_server_id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        columns, data = self.cmd.take_action(parsed_args)
        self.shares_mock.manage.assert_called_with(
            description=self._share.description,
            driver_options={'key1': 'value1', 'key2': 'value2'},
            export_path='10.0.0.1:/example_path',
            name=self._share.id,
            protocol='NFS',
            service_host='some.host@driver#pool',
            share_server_id=self._share.share_server_id,
            share_type=self._share_type.id,
            public=True,
        )
        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)

    @mock.patch('manilaclient.osc.v2.share.LOG')
    def test_share_adopt_wait_error(self, mock_logger):
        arglist = [
            'some.host@driver#pool',
            'NFS',
            '10.0.0.1:/example_path',
            '--wait',
        ]
        verifylist = [
            ('service_host', 'some.host@driver#pool'),
            ('protocol', 'NFS'),
            ('export_path', '10.0.0.1:/example_path'),
            ('wait', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_status', return_value=False):
            columns, data = self.cmd.take_action(parsed_args)
            self.shares_mock.manage.assert_called_with(
                description=None,
                export_path='10.0.0.1:/example_path',
                name=None,
                protocol='NFS',
                service_host='some.host@driver#pool',
            )

            mock_logger.error.assert_called_with(
                "ERROR: Share is in error state."
            )

            self.shares_mock.get.assert_called_with(self._share.id)
            self.assertCountEqual(self.columns, columns)
            self.assertCountEqual(self.datalist, data)

    def test_share_adopt_visibility_api_version_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.7"
        )

        arglist = [
            'some.host@driver#pool',
            'NFS',
            '10.0.0.1:/example_path',
            '--public',
        ]
        verifylist = [
            ('service_host', 'some.host@driver#pool'),
            ('protocol', 'NFS'),
            ('export_path', '10.0.0.1:/example_path'),
            ('public', True),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )

    def test_share_adopt_share_server_api_version_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            "2.48"
        )

        arglist = [
            'some.host@driver#pool',
            'NFS',
            '10.0.0.1:/example_path',
            '--share-server-id',
            self._share.share_server_id,
        ]
        verifylist = [
            ('service_host', 'some.host@driver#pool'),
            ('protocol', 'NFS'),
            ('export_path', '10.0.0.1:/example_path'),
            ('share_server_id', self._share.share_server_id),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestAbandonShare(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={'status': 'available'}
        )
        self.shares_mock.get.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.AbandonShare(self.app, None)

    def test_share_abandon(self):
        arglist = [
            self._share.id,
        ]
        verifylist = [
            ('share', [self._share.id]),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        result = self.cmd.take_action(parsed_args)
        self.shares_mock.unmanage.assert_called_with(self._share)
        self.assertIsNone(result)

    def test_share_abandon_wait(self):
        arglist = [self._share.id, '--wait']
        verifylist = [('share', [self._share.id]), ('wait', True)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_delete', return_value=True):
            result = self.cmd.take_action(parsed_args)
            self.shares_mock.unmanage.assert_called_with(self._share)
            self.assertIsNone(result)

    def test_share_abandon_wait_error(self):
        arglist = [self._share.id, '--wait']
        verifylist = [('share', [self._share.id]), ('wait', True)]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        with mock.patch('osc_lib.utils.wait_for_delete', return_value=False):
            self.assertRaises(
                osc_exceptions.CommandError, self.cmd.take_action, parsed_args
            )


class TestShareExportLocationShow(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share()
        self.shares_mock.get.return_value = self._share

        self._export_location = (
            manila_fakes.FakeShareExportLocation.create_one_export_location()
        )

        self.export_locations_mock.get.return_value = self._export_location

        # Get the command object to test
        self.cmd = osc_shares.ShareExportLocationShow(self.app, None)

    def test_share_show_export_location(self):
        arglist = [self._share.id, self._export_location.fake_uuid]
        verifylist = [
            ('share', self._share.id),
            ('export_location', self._export_location.fake_uuid),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        columns, data = self.cmd.take_action(parsed_args)
        self.export_locations_mock.get.assert_called_with(
            share=self._share, export_location=self._export_location.fake_uuid
        )

        self.assertEqual(tuple(self._export_location._info.keys()), columns)
        self.assertCountEqual(self._export_location._info.values(), data)


class TestShareExportLocationList(TestShare):
    columns = ['ID', 'Path', 'Preferred']

    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share()
        self.shares_mock.get.return_value = self._share

        self._export_locations = [
            manila_fakes.FakeShareExportLocation.create_one_export_location()
        ]

        self.export_locations_mock.list.return_value = self._export_locations

        self.values = (
            oscutils.get_dict_properties(e._info, self.columns)
            for e in self._export_locations
        )

        # Get the command object to test
        self.cmd = osc_shares.ShareExportLocationList(self.app, None)

    def test_share_list_export_location(self):
        arglist = [self._share.id]
        verifylist = [('share', self._share.id)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        columns, data = self.cmd.take_action(parsed_args)
        self.export_locations_mock.list.assert_called_with(share=self._share)

        self.assertEqual(self.columns, columns)
        self.assertCountEqual(self.values, data)


class TestExportLocationSet(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            methods={"set_metadata": None}
        )
        self.shares_mock.get.return_value = self._share

        self._export_location = (
            manila_fakes.FakeShareExportLocation.create_one_export_location(
                {'fake_share_instance_id': self._share.id}
            )
        )

        self.export_locations_mock.get.return_value = self._export_location

        self.cmd = osc_shares.ShareExportLocationSet(self.app, None)

    def test_share_set_export_location_property(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            '2.87'
        )
        arglist = [
            self._share.id,
            self._export_location.id,
            '--property',
            'Bobcat=manila',
        ]
        verifylist = [
            ('share', self._share.id),
            ('export_location', self._export_location.id),
            ('property', {'Bobcat': 'manila'}),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)
        self.export_locations_mock.set_metadata.assert_called_once_with(
            self._share.id,
            {'Bobcat': 'manila'},
            subresource=self._export_location.id,
        )

    def test_share_set_export_location_property_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            '2.87'
        )
        arglist = [
            self._share.id,
            self._export_location.id,
            '--property',
            'key=',
        ]
        verifylist = [
            ('share', self._share.id),
            ('export_location', self._export_location.id),
            ('property', {'key': ''}),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)

        self.export_locations_mock.set_metadata.assert_called_once_with(
            self._share.id, {'key': ''}, subresource=self._export_location.id
        )

        self.export_locations_mock.set_metadata.side_effect = (
            exceptions.BadRequest
        )
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestExportLocationUnset(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            methods={"set_metadata": None}
        )
        self.shares_mock.get.return_value = self._share

        self._export_location = (
            manila_fakes.FakeShareExportLocation.create_one_export_location(
                {'fake_share_instance_id': self._share.id}
            )
        )

        self.export_locations_mock.get.return_value = self._export_location

        self.cmd = osc_shares.ShareExportLocationUnset(self.app, None)

    def test_share_unset_export_location_property(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            '2.87'
        )
        arglist = [
            self._share.id,
            self._export_location.id,
            '--property',
            'Bobcat',
        ]
        verifylist = [
            ('share', self._share.id),
            ('export_location', self._export_location.id),
            ('property', ['Bobcat']),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)
        self.export_locations_mock.delete_metadata.assert_called_once_with(
            self._share.id, ['Bobcat'], subresource=self._export_location.id
        )

    def test_share_unset_export_location_property_exception(self):
        self.app.client_manager.share.api_version = api_versions.APIVersion(
            '2.87'
        )
        arglist = [
            self._share.id,
            self._export_location.id,
            '--property',
            'key',
        ]
        verifylist = [
            ('share', self._share.id),
            ('export_location', self._export_location.id),
            ('property', ['key']),
        ]

        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)

        self.export_locations_mock.delete_metadata.assert_has_calls(
            [
                mock.call(
                    self._share.id,
                    ['key'],
                    subresource=self._export_location.id,
                )
            ]
        )

        self.export_locations_mock.delete_metadata.side_effect = (
            exceptions.NotFound
        )
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestShowShareProperties(TestShare):
    properties = {'key1': 'value1', 'key2': 'value2'}

    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={'metadata': osc_fakes.FakeResource(info=self.properties)},
            methods={'get_metadata': None},
        )
        self.shares_mock.get.return_value = self._share
        self.shares_mock.get_metadata.return_value = self._share.metadata

        # Get the command object to test
        self.cmd = osc_shares.ShowShareProperties(self.app, None)

        self.datalist = tuple(self._share.metadata._info.values())
        self.columns = tuple(self._share.metadata._info.keys())

    def test_share_show_properties(self):
        arglist = [self._share.id]
        verifylist = [("share", self._share.id)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        columns, data = self.cmd.take_action(parsed_args)
        self.shares_mock.get.assert_called_with(self._share.id)
        self.shares_mock.get_metadata.assert_called_with(self._share)

        self.assertCountEqual(self.columns, columns)
        self.assertCountEqual(self.datalist, data)


class TestShareRevert(TestShare):
    def setUp(self):
        super().setUp()

        self.share = manila_fakes.FakeShare.create_one_share(
            attrs={'revert_to_snapshot_support': True},
            methods={'revert_to_snapshot': None},
        )
        self.share_snapshot = (
            manila_fakes.FakeShareSnapshot.create_one_snapshot(
                attrs={'share_id': self.share.id}
            )
        )
        self.shares_mock.get.return_value = self.share
        self.snapshots_mock.get.return_value = self.share_snapshot

        self.cmd = osc_shares.RevertShare(self.app, None)

    def test_share_revert(self):
        arglist = [self.share_snapshot.id]
        verifylist = [('snapshot', self.share_snapshot.id)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self.shares_mock.get.assert_called_with(self.share_snapshot.share_id)
        self.share.revert_to_snapshot.assert_called_with(self.share_snapshot)
        self.assertIsNone(result)

    def test_share_revert_exception(self):
        arglist = [self.share_snapshot.id]
        verifylist = [('snapshot', self.share_snapshot.id)]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)

        self.share.revert_to_snapshot.side_effect = Exception()
        self.assertRaises(
            osc_exceptions.CommandError, self.cmd.take_action, parsed_args
        )


class TestShareMigrationStart(TestShare):
    def setUp(self):
        super().setUp()

        self.new_share_type = manila_fakes.FakeShareType.create_one_sharetype()
        self.share_types_mock.get.return_value = self.new_share_type

        self.new_share_network = (
            manila_fakes.FakeShareNetwork.create_one_share_network()
        )
        self.share_networks_mock.get.return_value = self.new_share_network

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={'status': 'available'}, methods={'migration_start': None}
        )
        self.shares_mock.get.return_value = self._share

        self.shares_mock.manage.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.ShareMigrationStart(self.app, None)

    def test_migration_start_with_new_share_type(self):
        """Test with new_share_type"""
        arglist = [
            self._share.id,
            'host@driver#pool',
            '--preserve-metadata',
            'False',
            '--preserve-snapshots',
            'False',
            '--writable',
            'False',
            '--nondisruptive',
            'False',
            '--new-share-type',
            self.new_share_type.id,
            '--force-host-assisted-migration',
            'False',
        ]
        verifylist = [
            ('share', self._share.id),
            ('host', 'host@driver#pool'),
            ('preserve_metadata', 'False'),
            ('preserve_snapshots', 'False'),
            ('writable', 'False'),
            ('nondisruptive', 'False'),
            ('new_share_type', self.new_share_type.id),
            ('force_host_assisted_migration', 'False'),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.migration_start.assert_called_with(
            "host@driver#pool",
            'False',
            'False',
            'False',
            'False',
            'False',
            None,
            self.new_share_type.id,
        )
        self.assertIsNone(result)

    def test_migration_start_with_new_share_network(self):
        """Test with new_share_network"""

        arglist = [
            self._share.id,
            'host@driver#pool',
            '--preserve-metadata',
            'False',
            '--preserve-snapshots',
            'False',
            '--writable',
            'False',
            '--nondisruptive',
            'False',
            '--new-share-network',
            self.new_share_network.id,
            '--force-host-assisted-migration',
            'False',
        ]
        verifylist = [
            ('share', self._share.id),
            ('host', 'host@driver#pool'),
            ('preserve_metadata', 'False'),
            ('preserve_snapshots', 'False'),
            ('writable', 'False'),
            ('nondisruptive', 'False'),
            ('new_share_network', self.new_share_network.id),
            ('force_host_assisted_migration', 'False'),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.migration_start.assert_called_with(
            "host@driver#pool",
            'False',
            'False',
            'False',
            'False',
            'False',
            self.new_share_network.id,
            None,
        )
        self.assertIsNone(result)


class TestShareMigrationCancel(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={'status': 'migrating'}, methods={'migration_cancel': None}
        )
        self.shares_mock.get.return_value = self._share

        self.shares_mock.manage.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.ShareMigrationCancel(self.app, None)

    def test_migration_cancel(self):
        arglist = [self._share.id]
        verifylist = [
            ('share', self._share.id),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.migration_cancel.assert_called
        self.assertIsNone(result)


class TestShareMigrationComplete(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={'status': 'migrating'}, methods={'migration_complete': None}
        )
        self.shares_mock.get.return_value = self._share

        self.shares_mock.manage.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.ShareMigrationComplete(self.app, None)

    def test_migration_complete(self):
        arglist = [self._share.id]
        verifylist = [
            ('share', self._share.id),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        result = self.cmd.take_action(parsed_args)
        self._share.migration_complete.assert_called
        self.assertIsNone(result)


class TestShareMigrationShow(TestShare):
    def setUp(self):
        super().setUp()

        self._share = manila_fakes.FakeShare.create_one_share(
            attrs={
                'status': 'available',
                'task_state': 'migration_in_progress',
            },
            methods={
                'migration_get_progress': (
                    "<Response [200]>",
                    {
                        'total_progress': 0,
                        'task_state': 'migration_in_progress',
                        'details': {},
                    },
                )
            },
        )
        self.shares_mock.get.return_value = self._share

        self.shares_mock.manage.return_value = self._share

        # Get the command objects to test
        self.cmd = osc_shares.ShareMigrationShow(self.app, None)

    def test_migration_show(self):
        arglist = [self._share.id]
        verifylist = [
            ('share', self._share.id),
        ]
        parsed_args = self.check_parser(self.cmd, arglist, verifylist)
        self.cmd.take_action(parsed_args)
        self._share.migration_get_progress.assert_called


class TestShareRestore(TestShare):
    def setUp(self):
        super().setUp()

        self.share = manila_fakes.FakeShare.create_one_share(
            methods={'restore': None}
        )
        self.shares_mock.get.return_value = self.share
        self.cmd = osc_shares.RestoreShare(self.app, None)

        def test_share_restore(self):
            arglist = [self.share.name]
            verifylist = [('share', [self.share.name])]
            parsed_args = self.check_parser(self.cmd, arglist, verifylist)
            result = self.cmd.take_action(parsed_args)

            self.shares_mock.get.assert_called_with(self.share)
            self.share.restore.assert_called_with(self.share)
            self.assertIsNone(result)

        def test_share_restore_exception(self):
            arglist = [self.share.name]
            verifylist = [('share', [self.share.name])]
            parsed_args = self.check_parser(self.cmd, arglist, verifylist)
            self.share.restore.side_effect = Exception()
            self.assertRaises(
                osc_exceptions.CommandError, self.cmd.take_action, parsed_args
            )
