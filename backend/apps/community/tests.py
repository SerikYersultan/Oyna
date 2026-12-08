from django.db import IntegrityError, transaction
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.facilities.models import City
from apps.facilities.test_sprint_2 import client_for, fixture, mutate

from .models import MemberRole, Membership, MembershipRequest, Profile

COMMUNITY = "/api/v1/community/"
PLAYERS = COMMUNITY + "players/"
TEAMS = COMMUNITY + "teams/"
REQUESTS = COMMUNITY + "requests/"


def fields(name, **changes):
    return {
        "display_name": name,
        "city": "almaty",
        "sports": ["football"],
        "level": "ADVANCED",
        "positions": ["forward"],
        "availability": ["5-evening"],
        "avatar": "mint",
        "is_public": True,
        "show_details": True,
        **changes,
    }


class CommunityTests(APITestCase):
    def setUp(self):
        self.owner, self.city, self.sport = fixture()
        self.players = [User.objects.create_user(f"community{index}@example.test") for index in range(6)]
        self.captain, self.member, self.stranger, *_ = [client_for(player) for player in self.players]

    def profile(self, index, **data):
        result = mutate(
            client_for(self.players[index]), "put", PLAYERS + "me/", fields(f"Player {index}", **data)
        )
        self.assertEqual(result.status_code, 200, result.content)
        return result.json()

    def team(self, **changes):
        result = mutate(
            self.captain,
            "post",
            TEAMS + "create/",
            {
                "name": "Demo Rovers",
                "city": "almaty",
                "sport": "football",
                "level": "ADVANCED",
                "positions": ["forward", "midfielder"],
                "availability": ["5-evening", "1-evening"],
                **changes,
            },
        )
        self.assertEqual(result.status_code, 201, result.content)
        return TEAMS + result.json()["id"] + "/"

    def decision(self, client, row, action):
        return mutate(client, "post", f"{REQUESTS}{row['id']}/decision/", {"action": action})

    def invite(self, team, index=1, client=None):
        return mutate(
            client or self.captain, "post", team + "invite/", {"player_id": str(self.players[index].pk)}
        )

    def test_a44_profile_creation_validation_and_csrf(self):
        home = PLAYERS + "me/"
        self.assertEqual(self.member.get(home).json()["is_public"], False)
        self.assertEqual(self.member.put(home, fields("Name"), format="json").status_code, 403)
        for payload in (
            fields("x", positions=["false"]),
            fields("x", availability=["7-evening"]),
            fields("x", sports=["football", "football"]),
            fields("x", city="missing"),
            fields("x", avatar="https://example.test/photo"),
            fields("x", email="fake@example.test"),
        ):
            self.assertEqual(mutate(self.member, "put", home, payload).status_code, 400)
        self.assertEqual(self.profile(1)["display_name"], "Player 1")
        self.assertEqual(Profile.objects.count(), 1)
        self.assertEqual(mutate(client_for(self.owner), "put", home, fields("Owner")).status_code, 403)

    def test_a45_discovery_and_privacy(self):
        visible = self.profile(1)
        minimal = self.profile(2, show_details=False, about="Hidden bio", availability=["1-morning"])
        hidden = self.profile(3, is_public=False)
        self.assertEqual(self.client.get(PLAYERS).json()["count"], 2)
        self.assertEqual(self.client.get(PLAYERS, {"sport": "football", "city": "almaty"}).json()["count"], 1)
        self.assertEqual(self.client.get(PLAYERS, {"q": "Player 2"}).json()["count"], 1)
        self.assertEqual(self.client.get(PLAYERS, {"availability": "5-evening"}).json()["count"], 1)
        self.assertEqual(self.client.get(PLAYERS, {"availability": "1-morning"}).json()["count"], 0)
        public = self.client.get(f"{PLAYERS}{minimal['id']}/").json()
        self.assertEqual((public["city"], public["availability"], public["about"]), (None, [], ""))
        self.assertNotIn("email", self.client.get(f"{PLAYERS}{visible['id']}/").json())
        self.assertEqual(self.client.get(f"{PLAYERS}{hidden['id']}/").status_code, 404)
        self.assertEqual(self.stranger.get(f"{PLAYERS}{minimal['id']}/").json()["about"], "")
        self.assertEqual(self.stranger.get(PLAYERS + "me/").json()["about"], "Hidden bio")

    def test_a46_team_edit_browse_and_permissions(self):
        self.profile(0)
        team = self.team()
        self.assertEqual(self.captain.get(team).json()["my_role"], "CAPTAIN")
        self.assertEqual(self.client.get(team).json()["members"][0]["display_name"], "Player 0")
        edit = {"name": "Renamed Rovers", "city": "almaty", "sport": "football", "recruiting": False}
        self.assertEqual(mutate(self.member, "put", team + "edit/", edit).status_code, 403)
        self.assertEqual(mutate(self.captain, "put", team + "edit/", edit).json()["name"], "Renamed Rovers")
        self.assertEqual(self.client.get(TEAMS, {"q": "renamed", "sport": "football"}).json()["count"], 1)
        self.assertEqual(self.client.get(TEAMS, {"q": "missing"}).json()["count"], 0)
        self.assertEqual(
            mutate(self.member, "post", team + "apply/", {}).json()["error"]["code"], "RECRUITMENT_CLOSED"
        )
        self.assertEqual(mutate(self.captain, "post", team + "leave/", {}).status_code, 409)

    def test_a47_application_accept_leave_rejoin_and_constraints(self):
        self.profile(1)
        team = self.team()
        self.assertEqual(
            mutate(self.stranger, "post", team + "apply/", {}).json()["error"]["code"],
            "PUBLIC_PROFILE_REQUIRED",
        )
        first = mutate(self.member, "post", team + "apply/", {})
        repeated = mutate(self.member, "post", team + "apply/", {})
        self.assertEqual((first.status_code, repeated.status_code), (201, 200))
        self.assertEqual(first.json()["id"], repeated.json()["id"])
        self.assertEqual(self.invite(team).status_code, 409)
        self.assertEqual(self.decision(self.stranger, first.json(), "accept").status_code, 404)
        self.assertEqual(self.decision(self.member, first.json(), "accept").status_code, 403)
        for _ in range(2):
            self.assertEqual(self.decision(self.captain, first.json(), "accept").json()["status"], "ACCEPTED")
        membership = Membership.objects.get(player=self.players[1])
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.create(team=membership.team, player=membership.player, role=MemberRole.MEMBER)
        self.assertEqual(self.member.get(team).json()["my_role"], "MEMBER")
        self.assertEqual(mutate(self.member, "post", team + "leave/", {}).status_code, 204)
        self.assertIsNotNone(self.member.get(COMMUNITY + "memberships/").json()["results"][0]["left_at"])
        self.assertEqual(self.member.get(team).json()["member_count"], 1)
        self.assertEqual(mutate(self.member, "post", team + "apply/", {}).status_code, 201)
        self.assertEqual(MembershipRequest.objects.count(), 2)

    def test_a48_invitations_reject_withdraw_and_permissions(self):
        self.profile(1)
        team = self.team()
        self.assertEqual(self.invite(team, client=self.stranger).status_code, 403)
        row = self.invite(team).json()
        self.assertEqual(self.member.get(REQUESTS).json()["results"][0]["outgoing"], False)
        self.assertEqual(self.stranger.get(REQUESTS).json()["count"], 0)
        self.assertEqual(self.decision(self.captain, row, "reject").status_code, 403)
        self.assertEqual(self.decision(self.member, row, "reject").json()["status"], "REJECTED")
        another = self.invite(team).json()
        self.assertNotEqual(another["id"], row["id"])
        self.assertEqual(self.decision(self.captain, another, "withdraw").json()["status"], "WITHDRAWN")
        self.assertEqual(self.decision(self.member, another, "accept").status_code, 409)
        invite = self.invite(team)
        self.assertEqual(self.decision(self.member, invite.json(), "accept").json()["status"], "ACCEPTED")
        self.assertEqual(Membership.objects.filter(player=self.players[1], left_at__isnull=True).count(), 1)

    def test_a49_explainable_rank_ties_missing_values_filters_and_private_profiles(self):
        self.profile(0)
        self.profile(1)
        self.profile(2)
        self.profile(3, city=None, level="", sports=[], positions=[], availability=[])
        self.profile(4, is_public=False)
        self.profile(5, show_details=False)
        team = self.team()
        path = team + "recommendations/"
        self.assertEqual(self.stranger.get(path).status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 401)
        result = self.captain.get(path).json()["results"]
        self.assertEqual(
            [row["player"]["display_name"] for row in result],
            ["Player 1", "Player 2", "Player 3", "Player 5"],
        )
        self.assertEqual([row["score"] for row in result], [79, 79, 0, 0])
        self.assertEqual(
            result[0]["breakdown"], {"city": 30, "availability": 12, "level": 20, "positions": 7, "sport": 10}
        )
        self.assertEqual(result[0]["reasons"]["availability"], "Matched 1 of 2 preferred time windows.")
        self.assertEqual(result[3]["reasons"]["city"], "The player keeps this preference private.")
        self.assertEqual(self.captain.get(path).json()["results"], result)
        city = City.objects.create(name="Another city", slug="another")
        self.assertEqual(self.captain.get(path, {"city": city.slug}).json()["count"], 0)
        self.assertEqual(self.captain.get(path, {"city": "almaty", "sport": "football"}).json()["count"], 2)
        self.decision(self.member, self.invite(team).json(), "accept")
        self.assertEqual(self.captain.get(path).json()["count"], 3)
