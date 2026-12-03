-- ������� ����������  ( ������ ��������� ��������)
Avt = {}
Avt.Pack_Dive = 
 { 	
 -- �������� ������� � ���� �� ����� (���� ����� ���������� �������� ���������,) ���� ���������� ������ ��������� 1, �� ���� � ��������� 2. ���� ��������, �� �������� � ���� ��������� ��������� 3
	{ behavior = "DefendShip", next_behavior = { 1, 2 }, possible_stack = { 3, }, },
	-- ������ �� ����� �� ������ � ��������� "�� ����"
	{ behavior = "Dive", next_behavior = { 2, } }, 
	-- ���� � ������� �� ������� ������ ��� ����� 0.5, �� �������� ��������� "���������", 
	{ 	behavior = "BigEvade", 		
		conditions	= { -- ��� ���������
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					--condition_type = AICondition.ArmorLessThen,
					--param = 0.5,
				},
			},  
	}, 
	--{ behavior = "MapExit",   }, 
 }
 
-- ������� �� ����� ���������� = ������� ��� �������- �������, �� ���� ��� ����� ������� ��������� ������
--������� - ������
--    ����� ����
--    ����� � �������
--    ������� � ����
--    ��������
--        �������� �� ����
--    ������� ���� ���� �� (������ ���� ����� � ���������� OnHide)
Avt.DistanceHitAndRun = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3 },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 4, 2, 3, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 350,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 150, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 250,
		},
		
	-- ���� �������� �� �����, �������� ���� ���� � ������� ���������, ���� _�������������_4 �������� ����������, �� ��������� ������� �������. ���� ���� ��������� - ���������������
	{ behavior = "DistanceShoot", next_behavior = { 4, 5, 3, 2, 1 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 120,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 400, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{
					condition_type = AICondition.VisibleTarget, -- �������������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	--	possible_stack = { 3, }, 
	},
	--
	{ 	behavior = "Hide", 
		next_behavior = { 4, 1, 2, 3 },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.ArmorLessThen,
					param = 0.8,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.Target,
				},
			},  
	}, 
	{ 	behavior = "Drifting", 
		next_behavior = { 3, 1, 5 },
		conditions	= { -- ��� ���������
				--conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.2,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.ArmorLessThen,
					param = 0.35,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	}, 
}

--
Avt.DistanceHitAndStrafe = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3 },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 4, 2, 3, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 350,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 150, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 250,
		},
		
	-- ���� �������� �� �����, �������� ���� ���� � ������� ���������, ���� _�������������_4 �������� ����������, �� ��������� ������� �������. ���� ���� ��������� - ���������������
	{ behavior = "DistanceShoot", next_behavior = { 4, 5, 3, 2, 1 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 120,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 400, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{
					condition_type = AICondition.VisibleTarget, -- �������������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	--	possible_stack = { 3, }, 
	},
	--
	{ 	behavior = "Hide", 
		next_behavior = { 4, 1, 2, 3 },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.ArmorLessThen,
					param = 0.8,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.Target,
				},
			},  
	}, 
	{ 	behavior = "Strafe", 
		next_behavior = { 3, 5 },
		conditions	= { -- ��� ���������
				--conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.2,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.ArmorLessThen,
					param = 0.35,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
		param = { ai.AiStrafeDirection.UP, ai.AiStrafeDirection.DOWN },  --ai.AiStrafeDirection.LEFT, ai.AiStrafeDirection.RIGHT 
	}, 
}




-- �� �� ��� � ���������� �� ���������� <1000m
Avt.CloseHitAndRun = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3 },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 4, 2, 3, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 100,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 60,
	},
		
	-- ���� �������� �� �����, �������� ���� ���� � ������� ���������, ���� _�������������_4 �������� ����������, �� ��������� ������� �������. ���� ���� ��������� - ���������������
	{ behavior = "DistanceShoot", next_behavior = { 4, 3, 2, 1 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistLess,
					param = 130, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{
					condition_type = AICondition.VisibleTarget, -- �������������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	},
	--
	{ 	behavior = "Hide", 
		next_behavior = { 4, 1, 2, 3 },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.ArmorLessThen,
					param = 0.8,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.Target,
				},
			},  
	}, 
	
}

-- ������ ��� �������
--[[ Avt.AttackAndRun = {  
	{ behavior = "FindTarget", next_behavior = { 1, 2, }, 
		conditions	= { { condition_type = AICondition.NoTarget, }, },
	}, -- ������ ����� ����
	{ behavior = "Attack", next_behavior = { 3, 1, 2, }, -- ������� ���� �� �������� ���������
		conditions	= { { condition_type = AICondition.Target, }, },
		param = 5, -- ����� �����
	},
	{ behavior = "Hide", next_behavior = { 3, 1, 2, },
		conditions	= { 
				conditions_and = true,
				{	condition_type = AICondition.ArmorLessThen, param = 0.8, },
				{	condition_type = AICondition.Target, },
			},  
	}, 
} ]]

-- �������  ���� �� ����, �� ���������, ������ ���� ��� � 6 ���.
Avt.AttackAndRun = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	-- ������� ���� �� �������� ���������
	{ behavior = "Attack", next_behavior = { 3, 1, 2, }, 
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{
					condition_type = AICondition.Target,
				},
			},
			--param = 5, -- ����� �����
		},
		
	--
	{ 	behavior = "Hide", 
		next_behavior = { 3, 1, 2, },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.ArmorLessThen,
					param = 0.8,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.Target,
				},
			},  
	}, 
}




-- �������  ���� �� ����, �� ���������, ������ ���� ��� � 6 ���.
Avt.GuardPoint = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	-- 
	{ behavior = "Guard", next_behavior = { 1, 3, 2, }, 
			param = 200, -- ���� ����������
	},
	
	{ 	behavior = "Drifting", 
		next_behavior = { 2 },
		conditions	= { -- ��� ���������
				--conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.5,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},
			},  
	}, 
}

--Ship_Gen_Event_Goblin
Avt.GoblinRunAway = {
	{ 	behavior = "Hide", 
		next_behavior = { 2, 1, }, 
		-- ���������� ���, ���� ������ �� ���������� �� ������ ��� ��������
--[[		conditions	= { -- ��� ���������
			},  
			]]
		
	}, 
	{ 	behavior = "EscapeByPortal", 
		param = 30, -- ����� ������ � ������
		next_behavior = { 2, 1, },
		-- ���������� ���, ���� ������ �� ���������� �� ������ ��� ��������
		conditions	= { -- ��� ���������
				{ -- ��� ����� ������ 
					condition_type = AICondition.DistMore,
					param = 450,
					target = {   -- ���� ��������� 
						class 			= ai.SpellTargetClass.SHIP,
						relationship	= ai.SpellTargetRelationship.ENEMY,
						range			= 450,
						-- AROUND
						},
				},
				{ -- ��� 
					condition_type = AICondition.TargetNotTrace,
					target = {   -- ���� ��������� 
						class 			= ai.SpellTargetClass.SHIP,
						relationship	= ai.SpellTargetRelationship.ENEMY,
						range			= 450,
						},
				},
			}, 
	}, 
}


-- ������� ��������� ���� -- ���� ������ �� �������� ������ (��� �� � ���� ��������) (�������� FlyRoute), � ��������� ����� �����������
Avt.BossEasyPatrol ={
	--����������, ���� �� ���� �����
	{ 	behavior = "FindTarget",  -- �������, ���� �� ���� � ���� �����
		--next_behavior = { 1, 3, }, 
		next_behavior = { 1, 4, 3, 2 }, 
	}, 
	--"����� �� ����"
	{ 	behavior = "FlyRoute",   -- ���� ������ ���� (��� �����, �� ����� �� ����/ � ����)
		--next_behavior = { 1, 3, 2 }, 
		next_behavior = { 1, 4, 3, 2 }, 
	}, 
	--���
	{ 	behavior = "FlyToDistanceShoot",    -- ����� �� ��������� ��������
		--next_behavior = { 1, 4, 3, 2 }, 
		next_behavior = { 1, 4, 3, 2 }, 
		conditions	= { -- ��� ���������
			--conditions_and = true,
			--checkBattlefieldRadius = true, -- ���� ������� �� ����� �����, �� �������� �� ���������
			--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
			{  
				condition_type = AICondition.DistLess,
				param = 80,
				target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
			},
			{  
				condition_type = AICondition.DistMore,
				param = 350,
				target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
			},
			{
				condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
				target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
			}, 
		},
		param = 120,		-- ����������� ���������
	}, 
	{ 	behavior = "DistanceShoot",    -- �������� ����
		--next_behavior = { 4, 1, 3, 2 }, 
		next_behavior = { 1, 4, 3, 2 }, 
		conditions	= { -- ��� ���������
			checkBattlefieldRadius = true, -- ���� ������� �� ����� �����, �� �������� �� ���������
			conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
			{  
				condition_type = AICondition.DistMore,
				param = 50, -- ����� ������ �������� ������
				target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
			},
			{  
				condition_type = AICondition.DistLess,
				param = 370,
				target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
			},
			{
				condition_type = AICondition.VisibleTarget, -- �������������
				target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
			},
		}, 		
	}, 
}



-- ��������- "���������" ���������
Avt.Dive = 
{
	{ behavior = "Dive", next_behavior = { 1, } }, 
}
-- ������ ���� ����� � ������
Avt.CloseDive = 
{
	{ behavior = "Dive", next_behavior = { 1, },  param = 3, }, 
}

Avt.CloseDiveNearBoss =  
-- ���� ���� ���� � �� ��� �� ������ � �����. 
-- ���� ���� ���� � ��� ������, �� �������
-- ����� ������ Dive
{
	{ behavior = "Guard", next_behavior = { 1, 2, 3, 4 },  -- ���� ���� ������ ������� ���
		conditions	= { -- ��� ���������
			{  
				condition_type = AICondition.DistMore,
				param 	= 300, 
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},},
		param = 300, -- ���� ����������
	},
	{ behavior = "Dive", next_behavior = { 1, 2, 3, 4 }, param = 3, },  -- ��������� ����
 	{ behavior = "EscapeByPortal", next_behavior = { 3, 2 },  -- ���� � �����
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.NoTarget,
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},
			{
				condition_type = AICondition.EmptyAgroList,
			}, },
		param = 2, -- ����� �� �����
	},
	--DefendShip -- ������ ����� � ������
	{ behavior = "DefendShip", next_behavior = {  2, 4, 3 }, }, 
}

----------------------------------------------------
Avt.DistanceHitAndRunNearBoss = 
-- ���� ���� ���� � �� ��� �� ������ � �����. 
-- ���� ���� ���� � ��� ������, �� �������
-- ����� ������ ��������, ���� ����� ����� ��������, �� �������
{
	{ behavior = "Guard", next_behavior = { 1, 5, 4, 3, 2, 6 }, 
		conditions	= { -- ��� ���������
			{  
				condition_type = AICondition.DistMore,
				param 	= 500, 
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},},
		param = 500, -- ���� ����������
	},
	
	--DefendShip -- ������ ����� � ������
	{ behavior = "DefendShip", next_behavior = {  5, 4, 3, 2, 6 }, }, 
--3
	{ behavior = "FlyToDistanceShoot", next_behavior = { 7, 1, 5, 4, 3, 2, 6 },   -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 300,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 75, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 120,
	},
--4
	-- ���� �������� �� �����, �������� ���� ���� � ������� ���������, ���� _�������������_4 �������� ����������, �� ��������� ������� �������. ���� ���� ��������� - ���������������
	{ behavior = "DistanceShoot", next_behavior = { 7, 1, 5, 4, 3, 2, 6 },  
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistLess,
					param = 300, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistMore,
					param = 50,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{
					condition_type = AICondition.VisibleTarget, -- �������������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	},
--5
	{ 	behavior = "Hide", 
		next_behavior = { 5, 4, 3, 2, 6 }, 
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.ArmorLessThen,
					param = 0.8,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
--[[ 				{
					condition_type = AICondition.Target,
				}, ]]
			},  
	},  
--6
 	{ behavior = "EscapeByPortal", next_behavior = { 5, 4, 3, 6, 2 }, 
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.NoTarget,
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},
			{
				condition_type = AICondition.EmptyAgroList,
			}, },
		param = 2, -- ����� �� �����
	}, 
--7
	{ 	behavior = "FindTarget",  -- �������, ���� �� ���� � ���� �����
		next_behavior =  { 7, 5, 4, 3, 2, 6 }, 
	}, 
}


Avt.AttackAndRunNearBoss = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 4, 3, 2, 6, 5 },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	-- ������� ���� �� �������� ���������
	{ behavior = "Attack", next_behavior = { 1, 3, 4, 2, 5, 6 }, 
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{
					condition_type = AICondition.Target,
				},
			},
		--param = 12, -- ����� ����� (�� ��������)
	},
	{ 	behavior = "Hide", 
		next_behavior = { 3, 1, 2, 5 },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.ArmorLessThen,
					param = 0.5,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.Target,
				},
			},  
	}, 
	{ behavior = "Guard", next_behavior = { 4, 1, 3, 2, 6, 5 }, 
		conditions	= { -- ��� ���������
			{  
				condition_type = AICondition.DistMore,
				param 	= 500, 
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},},
		param = 500, -- ���� ����������
	},
	--DefendShip -- ������ ����� � ������
	{ behavior = "DefendShip", next_behavior = { 1, 4, 3, 2, 6, 5 }, }, 
 	{ behavior = "EscapeByPortal", next_behavior = { 6, 1, 3, 2 }, 
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.NoTarget,
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},
			{
				condition_type = AICondition.EmptyAgroList,
			}, },
		param = 2, -- ����� �� �����
	}, 
}

Avt.AttackTargetThenDieAndBlow =  -- ��������� �������� ����, ���� ���� ������� ��� ������ - ����������
{
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3 },  -- ������ ����� ����
	--[[  		conditions	= { -- ��� ���������
					{  
						condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
						target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
					},
			},   ]]
	--	param = { configId = "behavior_AttackEntityId" },  -- ���� �������������� --!!!
	},
	{ behavior = "Attack", next_behavior = { 1, 2, 3, }, param = 4, },  -- ��������� ����
 	{ behavior = "DieAndBlow", next_behavior = { 1, 2, 3 },  -- ���� ���� ������, �� �������������
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.NoTarget,
				target 	= { targetId = true },  -- ���� ����� ��� bot.targetId -- �������� ��� ��������-����������� ���� ��� ��������� ����
			},
			{
				condition_type = AICondition.EmptyAgroList,
			}, },
		--param = 2,
	}, 
}

--��� "���������" ��� ��������
Avt.DistanceHit150 = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3 },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 2, 3, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--cond0itions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 200,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 100, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 150,
		},
		
	-- ���� �������� �� �����, �������� ���� ���� � ������� ���������, ���� _�������������_4 �������� ����������, �� ��������� ������� �������. ���� ���� ��������� - ���������������
	{ behavior = "DistanceShoot", next_behavior = { 4, 3, 2, 1 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 70,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 250, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{
					condition_type = AICondition.VisibleTarget, -- �������������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	},
	{ 	behavior = "Drifting", 
		next_behavior = { 4, 3, 2, 1 },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.35,
				},				
				{
					condition_type = AICondition.ArmorLessThen,
					param = 0.95,
					--target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	}, 
}

--��� "���������" ��� ��������
Avt.DistanceHit300 = 
{ 
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3 },  -- ������ ����� ����
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 2, 3, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--cond0itions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 310,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 120, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 280,
		},
		
	-- ���� �������� �� �����, �������� ���� ���� � ������� ���������, ���� _�������������_4 �������� ����������, �� ��������� ������� �������. ���� ���� ��������� - ���������������
	{ behavior = "DistanceShoot", next_behavior = { 4, 3, 2, 1 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 110,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.DistLess,
					param = 311, -- ����� ������ �������� ������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{
					condition_type = AICondition.VisibleTarget, -- �������������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	},
	{ 	behavior = "Drifting", 
		next_behavior = { 4, 3, 2, 1 },
		conditions	= { -- ��� ���������
				conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.35,
				},				
				{
					condition_type = AICondition.ArmorLessThen,
					param = 0.95,
					--target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
	}, 
}

Avt.Ride =  -- ����� �� ���� + �������
{
	{ 	behavior = "FlyRoute",   -- ���� ������ ���� (��� �����, �� ����� �� ����/ � ����)
		next_behavior = { 1, }, 
	}, 
}

Avt.DefendShip = 
{
	{ behavior = "DefendShip", next_behavior = { 1, } }, 
}
Avt.DefendPlayerShip = 
{
	{ behavior = "DefendPlayerShip", next_behavior = { 1, } }, 
}

Avt.Hide = 
{
	{ behavior = "Hide", next_behavior = { 1, } }, 
}



-- �������� ��������� ��� "��������" ���������
Avt.EscapeByPortal =  
{
 	{ behavior = "EscapeByPortal", 
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.EmptyAgroList,
			}, 
			{
				condition_type = AICondition.LifeTimeMore,
				param 	= 3, 
			},
		},
		param = 6, -- ����� �� �����
	},
}
-- ������ ������� ������
Avt.ForceEscapeByPortal =  
{
 	{ behavior = "EscapeByPortal", next_behavior = { 1, } },
}

Avt.CaptureBeacon =
{
 	{ behavior = "CaptureBeacon", 
		--conditions	= { -- ������ ������ �������� ��� bot.CaptureBeaconId ���������� � ���������, ����� ����� � ���� ��������� 5 ���.
		param = 25, --  ���������� �� ������� ������ �� ����
	}
}
Avt.DefendStation =
{
 	{ behavior = "CaptureBeacon", 
		param = 60, --  ���������� �� ������� ������ �� ����
	}
}
Avt.Idle =
{
 	{ behavior = "Idle", }
}
Avt.Guard = -- ���� ���� ������ ������� ���
{
	{ behavior = "Guard", 
		conditions	= { -- ��� ���������
			{  
				condition_type = AICondition.DistMore,
				param 	= 300,  
				target 	= { configId = "behavior_guardEntityId" },  -- ���� ����������
			},},
		param = 300, -- ���� ����������
	},
}

--DefendShip -- ������ ����� � ������
Avt.DefendShip = { 
	{ behavior = "DefendShip", }, 
}

-- ������ �� ����, ���� ��������� ������
Avt.FlyRoute = { 
	{ 	behavior = "FlyRoute", }
}

Avt.HuntShip = {
	{ 	behavior = "HuntShip", }
}

-- ����+ ��������
Avt.ScanArea = {
	{ 	behavior = "ScanArea", }
}

--[[
��������� ������ ��� ������� - ����� �� �����������!!!
Avt.EscapeByPortal =  -- ������� ������ � �������  � ����
{
 	{ behavior = "EscapeByPortal", next_behavior = { 6, 1, 3, 2 }, 
		conditions	= { -- ��� ���������
			{
				condition_type = AICondition.EmptyAgroList,
			}, },
		param = 2, -- ����� �� �����
	}, 
}]]

Avt.Adv_AttackAndRun = 
{ 
	-- 1 �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3, 4 },  -- ������ ����� ���� { 1, 2, 3, 5 }
	},
	-- 2
	{ behavior = "FlyToDistanceShoot", next_behavior = { 3, 2, 1, 4 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 100,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 60, -- ����������� ���������
	},
	-- 3 ������� ���� �� �������� ���������
	{ behavior = "Attack", next_behavior = { 3, 5, 1, 2, 4 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{
					condition_type = AICondition.Target,
				},
				{  
					condition_type = AICondition.DistLess,
					param = 120,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.VisibleTarget,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},
			--param = 5, -- ����� �����
		},
		
	-- 4
	{ 	behavior = "Adv_EscapeByPortal", 
		next_behavior = { 4, 1, },
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.EmptyAgroList,
			}, 
		},
		param = 45, -- ����� �� �����
	},
	-- 5
	{ 	behavior = "Strafe", 
		next_behavior = { 3, 5 },
		conditions	= { -- ��� ���������
				--conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.2,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.ArmorLessThen,
					param = 0.35,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
		param = { ai.AiStrafeDirection.UP, ai.AiStrafeDirection.DOWN, ai.AiStrafeDirection.LEFT, ai.AiStrafeDirection.RIGHT },  --
	}, 
}

Avt.Adv_Attack = 
{ 
	-- 1 �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 1, 2, 3, },  -- ������ ����� ���� { 1, 2, 3, 5 }
	},
	-- 2
	{ behavior = "FlyToDistanceShoot", next_behavior = { 3, 2, 1, },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 100,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 60, -- ����������� ���������
	},
	-- 3 ������� ���� �� �������� ���������
	{ behavior = "Attack", next_behavior = { 3, 4, 1, 2, }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{
					condition_type = AICondition.Target,
				},
				{  
					condition_type = AICondition.DistLess,
					param = 120,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.VisibleTarget,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},
			--param = 5, -- ����� �����
	},
		
	-- 4
	{ 	behavior = "Strafe", 
		next_behavior = { 3, 4 },
		conditions	= { -- ��� ���������
				--conditions_and = true,
				{  -- �������� ����� ��������� ��������. ����� "�" ��� "���"
					condition_type = AICondition.Random,
					param = 0.2,
					--target = { },  -- ���� ������ �� ������, �� ����� ������� ���
				},				
				{
					condition_type = AICondition.ArmorLessThen,
					param = 0.35,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},  
		param = { ai.AiStrafeDirection.UP, ai.AiStrafeDirection.DOWN, ai.AiStrafeDirection.LEFT, ai.AiStrafeDirection.RIGHT },  --
	}, 
}

Avt.Adv_AttackAndPatrol = 
{ 
	{ 	behavior = "FlyRoute", 
		next_behavior = { 2, 1 },
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.EmptyAgroList,
			}, 
		},
	},
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 2, 3, 1 },  -- ������ ����� ���� { 1, 2, 3, 5 }
--[[  		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.NoTarget, -- ��� ���� ��� ��� ������ (bot.behavior_targetId)
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
		},   ]]
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 4, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				--conditions_or = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{  
					condition_type = AICondition.DistMore,
					param = 100,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 60, -- ����������� ���������
	},
	-- ������� ���� �� �������� ���������
	{ behavior = "Attack", next_behavior = { 4, 2, 1 }, 
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{
					condition_type = AICondition.Target,
				},
				{  
					condition_type = AICondition.DistLess,
					param = 120,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.VisibleTarget,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},
			--param = 5, -- ����� �����
		},
		
	--

}

Avt.PveStealth_AttackAndPatrol = 
{ 
	{ 	behavior = "FlyRoute", 
		next_behavior = { 2, 3, 1, 4 },
		conditions	= { -- ��� ���������
			conditions_and = true,
			{
				condition_type = AICondition.EmptyAgroList,
			}, 
		},
	},
	-- �������� � ���������� ������ ������
	{ behavior = "FindTarget", next_behavior = { 2, 3, 1, 4 },  -- ������ ����� ���� { 1, 2, 3, 5 }
	},
	{ behavior = "FlyToDistanceShoot", next_behavior = { 2, 3, 4, 1 },  -- ��������� ������ ���, ����� ��������� �� ��������� �������� ������� ����� "�� ����������", �� ��������� ����� ���� �� ����. ��� ������ ����� ���� �������� �� ������ �� ��� �� ���������� ��������. (�� ���� �������� �� ����� �� ����� ����)
		conditions	= { -- ��� ���������
				{  
					condition_type = AICondition.DistMore,
					param = 100,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
 				{
					condition_type = AICondition.TargetNotTrace, -- ���� ��� �� ���������
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				}, 
			},
			param = 60, -- ����������� ���������
	},
	-- ������� ���� �� �������� ���������
	{ behavior = "Attack", next_behavior = { 2, 4, 1, 3 },
		conditions	= { -- ��� ���������
				conditions_and = true, -- �������� ����� ��������� ��������.  �������� ����� "���" 
				{
					condition_type = AICondition.Target,
				},
				{  
					condition_type = AICondition.DistLess,
					param = 120,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
				{  
					condition_type = AICondition.VisibleTarget,
					target = { target = ai.SpellTargetGeneral.CONTEXT_TARGET },  -- ���� ������������
				},
			},
			--param = 5, -- ����� �����
		},
}