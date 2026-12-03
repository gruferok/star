
ProgramId = 
{
	NEWBIE_REWARD_1	= 0,
	OLDIE_REWARD_1	= 1,
	OLDIE_REWARD_2	= 2,
	OLDIE_REWARD_3	= 3,
}

--[[ExampleReward = 
{
	credits			= 5,
	gold		 	= 5,
	vessel_exp		= 5000,
	sticker			= "Billiard_01",
	tokens			= 5,
	premium			= 24,
	module			= "Weapon_Railgun_Basic_T1_Mk1",
	module_enchants	= 1, -- 1 ��� 0, ����������� � ���������� ���� ������
}]]

--[[Reward_RNew =  -- ������ ������� �� ��������
{
	gold		 	= 100,
}

Reward_RNew_T2 = 
{
	premium			= 72,
}

Reward_ROld_T2 = 
{
	gold			= 50,
}

Reward_ROld_T3 = 
{
	gold			= 250,
}

Reward_ROld_Final = 
{
	gold		 	= 500,
}]]


Reward_Newbie_boy =  
{
	premium		 	= 72,
}

Reward_Oldie_1 = 
{
	premium			= 24,
}

Reward_Oldie_2 = 
{
	premium			= 48,
}

Reward_Oldie_3 = 
{
	premium			= 72,
}





-- ��������! ��������� ���� ���������� ������ � ���� ������ ����� ����������� �������
ReferralsSettings = 
{
	referrer_gold_bonus_rate	= 0,
	
	-- ��������� ������� ��� ��������:
	-- ai.GameEvent.ACCOUNT_RANK_UP
	-- ai.GameEvent.PLAY_GAME
	-- ai.GameEvent.WIN_GAME
	
	--[[programs = 
	{
		[ ProgramId.NEWBIE_REWARD_1 ] = 
		{
		-- 100 ����� ������ ������ ��� �����������
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 1,
			rewards_referee 	= Reward_RNew,
		},
		
		[ ProgramId.OLDIE_REWARD_1 ] = 
		{
		-- 2 ��� �������� ��� ���������� ��������� 4 �����
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 6,
			rewards_referrer 	= Reward_ROld_T2,
		},
		
		[ ProgramId.OLDIE_REWARD_2 ] = 
		{
		-- 5 ���� �������� ��� ���������� ��������� 7 �����
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 9,
			rewards_referrer 	= Reward_ROld_T3,
		},
	
		[ ProgramId.OLDIE_REWARD_3 ] = 
		{
		-- 500 GS ��� ���������� ��������� 10 �����
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 12,
			rewards_referrer 	= Reward_ROld_Final,
		},]]
		
		programs = 
	{
		[ ProgramId.NEWBIE_REWARD_1 ] = 
		{
		-- 3 ��� �������� ������� ��� ������ � ��������
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 1,
			rewards_referee 	= Reward_Newbie_boy,
		},
		
		[ ProgramId.OLDIE_REWARD_1 ] = 
		{
		-- 1 ���� �������� ��� ���������� �������� 6 �����
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 6,
			rewards_referrer 	= Reward_Oldie_1,
		},
		
		[ ProgramId.OLDIE_REWARD_2 ] = 
		{
		-- 2 ��� �������� ��� ���������� �������� 9 �����
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 9,
			rewards_referrer 	= Reward_Oldie_2,
		},
	
		[ ProgramId.OLDIE_REWARD_3 ] = 
		{
		-- 3 ��� �������� ��� ���������� �������� 12 �����
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			required_value		= 12,
			rewards_referrer 	= Reward_Oldie_3,
		},
		
		--[[������ ���������
		[ ProgramId.EXAMPLE_PROGRAM_1 ] = 
		{
			-- ��� ����� �������
			-- � ������ ������, ���������� �� ������-�� ����� (� ����� �����)
			required_action		= ai.GameEvent.ACCOUNT_RANK_UP,
			
			-- �������/���/�-�����-��������
			-- � ������ ������, �� ������ ����� ����� ����������
			required_value		= 2,
			
			-- ������� ������������� (������ 1 ���)
			rewards_referee 	= ExampleReward,
			
			-- ������� ������������� (������ ���)
			rewards_referrer	= ExampleReward,
		},]]--
	},
}