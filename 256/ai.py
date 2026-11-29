# 3.7 ～ 3.9 の Python のバージョンでエラーが発生しないようにするためのインポート
from __future__ import annotations
from marubatsu import Marubatsu, Markpat
from random import choice
from collections import defaultdict
from copy import deepcopy
from pprint import pprint
from tree import Mbtree
from tqdm import tqdm
from functools import wraps
from time import perf_counter
import numpy as np
from abc import ABCMeta, abstractmethod
import pickle
import gzip
import matplotlib.pyplot as plt
import japanize_matplotlib


def dprint(debug:bool, *args, **kwargs):
    """デバッグ表示を行う.
    
    debug が True の場合に、2 つ目以降の実引数を print で表示する
    
    Args:
        debug:
            True の場合にデバッグ表示を行う
            False の場合は何も表示しない
    
    """
    
    if debug:
        print(*args, **kwargs)

def ai_match(ai:list, params:list[dict]=[{}, {}], match_num:int=10000, mbparams:dict={}) -> dict:
    """AIどうしの対戦を行い、通算成績を表示する

    Args:
        ai:
            それぞれの手番を担当する AI の関数を指定する list
            0 番の要素が 〇 の手番、1 番の要素が × の手番を表す
            AI の処理を行う関数の仮引数は Marubatsu クラスのインスタンスで、
            着手を行う座標を表す (x, y) の形式の tuple を返すものとする
        params:
            それぞれの AI に渡すパラメータを要素として持つ list
            パラメータは、マッピング型の展開で AI に渡す
        match_num:
            対戦を行う回数
        mbparams:
            Marubatsu クラスのインスタンスを作成する際に実引数に記述するパラメータを表す dict
    
    Returns:
        通算成績を記録した dict
    """

    print(f"{ai[0].__name__} VS {ai[1].__name__}")
    
    mb = Marubatsu(**mbparams)

    # ai[0] VS ai[1] と ai[1] VS a[0] の対戦を match_num 回行い、通算成績を数える
    count_list = [ defaultdict(int), defaultdict(int)]
    for _ in tqdm(range(match_num)):
        count_list[0][mb.play(ai, params=params, verbose=False)] += 1
        count_list[1][mb.play(ai=ai[::-1], params=params[::-1], verbose=False)] += 1

    # ai[0] から見た通算成績を計算する
    count_list_ai0 = [
        # ai[0] VS ai[1] の場合の、ai[0] から見た通算成績
        { 
            "win": count_list[0][mb.CIRCLE],
            "lose": count_list[0][mb.CROSS],
            "draw": count_list[0][mb.DRAW],
        },
        # ai[1] VS ai[0] の場合の、ai[0] から見た通算成績
        { 
            "win": count_list[1][mb.CROSS],
            "lose": count_list[1][mb.CIRCLE],
            "draw": count_list[1][mb.DRAW],
        },
    ]           

    # 両方の対戦の通算成績の合計を計算する
    count_list_ai0.append({})
    for key in count_list_ai0[0]:
        count_list_ai0[2][key] = count_list_ai0[0][key] + count_list_ai0[1][key]

    # それぞれの比率を計算し、ratio_list に代入する
    ratio_list = [ {}, {}, {} ]
    for i in range(3):
        for key in count_list_ai0[i]:
            ratio_list[i][key] = count_list_ai0[i][key] / sum(count_list_ai0[i].values())
            
    # 各行の先頭に表示する文字列のリスト
    item_text_list = [ mb.board.MARK_TABLE[mb.CIRCLE], mb.board.MARK_TABLE[mb.CROSS], "total" ]    
    
    # 通算成績の回数と比率の表示
    width = max(len(str(match_num * 2)), 7)
    diff_list = [ ("count", count_list_ai0, f"{width}d"),
                  ("ratio", ratio_list, f"{width}.1%") ]
    for title, data, format in diff_list:
        print(title, end="")
        for key in data[0]:
            print(f" {key:>{width}}", end="")
        print()
        for i in range(3):
            print(f"{item_text_list[i]:5}", end="")
            for value in data[i].values():
                print(f" {value:{format}}", end="")
            print()
        print()
        
    return diff_list         

def ai_by_score(eval_func):
    """直前の手番のプレイヤーが有利になるほど高くなる評価値を利用した AI のラッパー関数を作成するデコレーター
    
    Args:
        eval_func:
            以下の仮引数と返り値を持つ評価関数
            仮引数: 
                mb:
                    評価値を計算する局面を表す Marubatsu クラスのインスタンス
                debug:
                    True の場合にデバッグ表示を行う
                パラメータ(必要なだけ):
                    評価値を計算するために必要なパラメーター
                
                返り値:
                    計算した評価値
            
    Returns:
        下記の wrapper で定義したラッパー関数
    """
    
    @wraps(eval_func)
    def wrapper(mb_orig:Marubatsu, debug:bool=False, *args, rand:bool=True, 
                analyze:bool=False, calc_score:bool=False, minimax=False, **kwargs):
        """評価値を利用した AI のラッパー関数型.

        mb_orig の局面に対して、eval_func の評価関数を使って、評価値を利用した
        アルゴリズムで着手を選択する
        評価関数は、直前の手番のプレイヤーが有利になるほど高くなる評価値を計算する必要がある

        Args:
            mb_orig: 
                現在の局面を表す Marubatsu クラスのインスタンス
            debug:
                True の場合にデバッグ表示を行う
            rand:
                True の場合は、最善手の中からランダムで着手を選択する
                False の場合は、先頭の最善手の着手を選択する
            analyze:
                False の場合に、着手する座標を表す tuple を返す
                True の場合に、候補手の一覧と、それぞれの合法手に着手した場合の評価値を
                表す下記の dict を返す
                    candidate: 
                        候補手の一覧を表す list
                    score_by_move: 
                        合法手をキーとし、そのキーの値に合法手を着手した場合の
                        評価値を代入した dict
            calc_score:
                True の場合に mborig の局面の評価値を返す
            minimax:
                True の場合に先手が有利になるほど高くなるミニマックス値を評価値として計算する
            *args:
            **kwargs:
                評価関数にそのまま渡す仮引数

        Returns:
            着手する座標を表す tuple または、
            候補手の一覧と、それぞれの合法手に着手した場合の評価値を表す dict
        """    

        if calc_score:
            score = eval_func(mb_orig, debug, *args, **kwargs)
            if minimax and mb_orig.turn == mb_orig.CIRCLE:
                score *= -1
            return score

        dprint(debug, "Start ai_by_score")
        dprint(debug, mb_orig)
        legal_moves = mb_orig.calc_legal_moves()
        dprint(debug, "legal_moves", legal_moves)
        best_score = float("-inf")
        best_moves = []
        if analyze:
            score_by_move = {}
        for move in legal_moves:
            dprint(debug, "=" * 20)
            dprint(debug, "move", move)
            mb_orig.move(move)
            dprint(debug, mb_orig)
            score = eval_func(mb_orig, debug, *args, **kwargs)
            mb_orig.unmove()
            dprint(debug, "score", score, "best score", best_score)
            if analyze:
                score_by_move[move] = score
            
            if best_score < score:
                best_score = score
                best_moves = [move]
                dprint(debug, "UPDATE")
                dprint(debug, "  best score", best_score)
                dprint(debug, "  best moves", best_moves)
            elif best_score == score:
                best_moves.append(move)
                dprint(debug, "APPEND")
                dprint(debug, "  best moves", best_moves)

        dprint(debug, "=" * 20)
        dprint(debug, "Finished")
        dprint(debug, "best score", best_score)
        dprint(debug, "best moves", best_moves)
        if analyze:
            return {
                "candidate": best_moves,
                "score_by_move": score_by_move,
            }
        elif rand:   
            return choice(best_moves)
        else:
            return best_moves[0]
        
    return wrapper

def ai_by_mmscore(eval_func):
    """ミニマックス値を利用した AI のラッパー関数を作成するデコレーター
    
    Args:
        eval_func:
            以下の仮引数と返り値を持つ評価関数
            仮引数: 
                mb:
                    評価値を計算する局面を表す Marubatsu クラスのインスタンス
                debug:
                    True の場合にデバッグ表示を行う
                パラメータ(必要なだけ):
                    評価値を計算するために必要なパラメーター
                
                返り値:
                    計算した評価値
            
    Returns:
        下記の wrapper で定義したラッパー関数
    """
        
    @wraps(eval_func)
    def wrapper(mb_orig, debug=False, *args, rand=True, share_tt=True,
                analyze=False, calc_score=False, **kwargs):
        """ミニマックス値を利用した AI のラッパー関数型.

        mb_orig の局面に対して、eval_func の評価関数を使って、評価値を利用した
        アルゴリズムで着手を選択する
        評価関数は先手が有利になるほど高くなるミニマックス値を評価値として計算する

        Args:
            mb_orig: 
                現在の局面を表す Marubatsu クラスのインスタンス
            debug:
                True の場合にデバッグ表示を行う
            share_tt:
                True の場合に子ノードの評価値を計算する際に置換表を共有する
            rand:
                True の場合は、最善手の中からランダムで着手を選択する
                False の場合は、先頭の最善手の着手を選択する
            analyze:
                False の場合に、着手する座標を表す tuple を返す
                True の場合に、候補手の一覧と、それぞれの合法手に着手した場合の評価値を
                表す下記の dict を返す
                    candidate: 
                        候補手の一覧を表す list
                    score_by_move: 
                        合法手をキーとし、そのキーの値に合法手を着手した場合の
                        評価値を代入した dict
            calc_score:
                True の場合に mborig の局面の評価値を返す
            *args:
            **kwargs:
                評価関数にそのまま渡す仮引数

        Returns:
            着手する座標を表す tuple または、
            候補手の一覧と、それぞれの合法手に着手した場合の評価値を表す dict
        """  
        
        if calc_score:
            score, count = eval_func(mb_orig, debug, *args, **kwargs)
            return score
        
        starttime = perf_counter()
        dprint(debug, "Start ai_by_mmscore")
        dprint(debug, mb_orig)
        legal_moves = mb_orig.calc_legal_moves()
        dprint(debug, "legal_moves", legal_moves)
        maxnode = mb_orig.turn == mb_orig.CIRCLE
        best_score = float("-inf") if maxnode else float("inf")
        best_moves = []
        tt = {} if share_tt else None
        totalcount = 0
        if analyze:
            score_by_move = {}
        for move in legal_moves:
            dprint(debug, "=" * 20)
            dprint(debug, "move", move)
            mb_orig.move(move)
            dprint(debug, mb_orig)
            score, count = eval_func(mb_orig, debug, tt=tt, *args, **kwargs)
            mb_orig.unmove()
            totalcount += count
            dprint(debug, "score", score, "best score", best_score)
            if analyze:
                score_by_move[move] = score
            
            if (maxnode and best_score < score) or (not maxnode and best_score > score):
                best_score = score
                best_moves = [move]
                dprint(debug, "UPDATE")
                dprint(debug, "  best score", best_score)
                dprint(debug, "  best moves", best_moves)
            elif best_score == score:
                best_moves.append(move)
                dprint(debug, "APPEND")
                dprint(debug, "  best moves", best_moves)

        dprint(debug, "=" * 20)
        dprint(debug, "Finished")
        dprint(debug, "best score", best_score)
        dprint(debug, "best moves", best_moves)
        bestmove = choice(best_moves) if rand else best_moves[0]
        if analyze:
            if share_tt:
                PV = []
                mb = deepcopy(mb_orig)
                while mb.status == mb.PLAYING:
                    PV.append(bestmove)
                    if mb.board.getmark_by_move(bestmove) != mb.EMPTY:
                        print("そのマスには着手済みです")
                        break
                    mb.move(bestmove)
                    hashable = mb.board_to_hashable()
                    if hashable in tt:
                        _, _, bestmove = tt[hashable]
                    else:
                        break                
            else:
                PV = bestmove
            return {
                "candidate": best_moves,
                "score_by_move": score_by_move,
                "tt": tt,
                "time": perf_counter() - starttime,
                "bestmove": PV[0],
                "score": best_score,
                "count": totalcount,
                "PV": PV,
            }
        else:
            return bestmove
        
    return wrapper

def ai_by_candidate(func):
    """評価値を利用しない AI のラッパー関数を作成するデコレーター
    
    Args:
        eval_func:
            以下の仮引数と返り値を持つ評価関数
            仮引数: 
                mb:
                    候補手の一覧を計算する局面を表す Marubatsu クラスのインスタンス
                debug:
                    True の場合にデバッグ表示を行う
                パラメータ(必要なだけ):
                    候補手の一覧を計算するために必要なパラメーター
                
                返り値:
                    候補手の一覧を表すデータ
            
    Returns:
        下記の wrapper で定義したラッパー関数
    """
        
    @wraps(func)
    def wrapper(mb:Marubatsu, debug:bool=False, *args, rand:bool=True, analyze:bool=False, **kwargs):
        """評価値を利用しない AI のラッパー関数型.

        mb の局面に対して、func を使って、候補手の一覧を計算し、
        それに対して仮引数 debug、rand、analyze の値に応じた処理を行う

        Args:
            mb: 
                現在の局面を表す Marubatsu クラスのインスタンス
            debug:
                True の場合にデバッグ表示を行う
            rand:
                True の場合は、最善手の中からランダムで着手を選択する
                False の場合は、先頭の最善手の着手を選択する
            analyze:
                False の場合に、着手する座標を表す tuple を返す
                True の場合に、候補手の一覧と、それぞれの合法手に着手した場合の評価値を
                表す下記の dict を返す。ただし、評価値は計算しないので、score_by_move の値は None とする
                    candidate: 
                        候補手の一覧を表す list
                    score_by_move: 
                        None
            *args:
            **kwargs:
                評価関数にそのまま渡す仮引数

        Returns:
            着手する座標を表す tuple または、
            候補手の一覧と、それぞれの合法手に着手した場合の評価値を表す dict
        """    
        
        candidate = func(mb, debug, *args, **kwargs)
        dprint(debug, "candidate", candidate)
        if analyze:
            return {
                "candidate": candidate,
                "score_by_move": None
            }
        else:
            if rand:
                return choice(candidate)
            else:
                return candidate[0]
        
    return wrapper

def show_progress(ai:list, winner:str, params=[{}, {}]):
    """指定した AIどうしの、指定した結果の対戦経過を表示する.

    ai で指定した AI どうしで、winner で指定した対戦結果が生じるまで
    対戦を行い、その対戦の経過を表示する
    winner で指定した対戦結果が生じないような AI どうしで対戦を行うと
    無限ループが発生する点に注意すること

    Args:
        ai:
            それぞれの手番を担当する AI の関数を指定する list
            0 番の要素が 〇 の手番、1 番の要素が × の手番を表す
            AI の処理を行う関数の仮引数は Marubatsu クラスのインスタンスで、
            着手を行う座標を表す (x, y) の形式の tuple を返すものとする
        winner:
            表示する対戦結果を表す文字列
        params:
            それぞれの AI に渡すパラメータを要素として持つ list
            パラメータは、マッピング型の展開で AI に渡す
    """
    
    mb = Marubatsu()
    while True:
        if mb.play(ai=ai, verbose=False, params=params) == winner:
            records = mb.records
            mb.restart()
            for move in records[1:]:
                mb.move(move)
                print(mb)
            break

@ai_by_candidate
def ai1(mb:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """左上から順に空いているマスを探し、最初に見つかったマスに着手する AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う        

    Returns:
        候補手の一覧を表す list
    """

    for y in range(mb.BOARD_SIZE):
        for x in range(mb.BOARD_SIZE):
            if mb.board.getmark(x, y) == mb.EMPTY:
                return [mb.board.xy_to_move(x, y)]

@ai_by_score
def ai1s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、左上から順に空いているマスを探し、最初に見つかったマスに着手する AI.

    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
    
    if mb.last_move is None:
        return 0
    else:
        x, y = mb.board.move_to_xy(mb.last_move)
        return 8 - (x + y * 3)

@ai_by_candidate
def ai2(mb:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """ランダムなマスに着手する AI.
    
    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        候補手の一覧を表す list
    """
    
    legal_moves = mb.calc_legal_moves()
    return legal_moves

@ai_by_score
def ai2s(mb:Marubatsu, debug:bool=False) -> float:
    """ランダムなマスに着手する AI の評価関数
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
    
    return 0

@ai_by_candidate
def ai3(mb:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """真ん中のマスに優先的に着手する AI.

    以下のルールで着手を行う
    1. 真ん中のマスが空いていれば、そこに着手する
    2. 真ん中のマスが空いていなければ、ランダムなマスに着手する
    
    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        候補手の一覧を表す list
    """
    
    if mb.board.getmark(1, 1) == mb.EMPTY:
        candidate = [mb.board.xy_to_move(1, 1)]
    else:
        candidate = mb.calc_legal_moves()
    return candidate

@ai_by_score
def ai3s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、真ん中のマスに優先的に着手する AI.

    以下のルールで着手を行う
    1. 真ん中のマスが空いていれば、そこに着手する
    2. 真ん中のマスが空いていなければ、ランダムなマスに着手する
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """   
    
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 1
    else:
        return 0

@ai_by_candidate
def ai4(mb:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """真ん中、隅のマスの順に優先的に着手する AI.

    以下のルールで着手を行う
    1. 真ん中のマスが空いていれば、そこに着手 する
    2. 真ん中のマスが空いていなければ、次に四隅のマスを左上から順に調べ、最初に見つかった、空いているマスに着手 する
    3. 四隅も空いていなければ、ランダムなマスに着手 する
    
    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う

    Returns:
        候補手の一覧を表す list
    """ 
    
    if mb.board.getmark(1, 1) == mb.EMPTY:
        return [mb.board.xy_to_move(1, 1)]
    for y in range(0, 3, 2):
        for x in range(0, 3, 2):
            if mb.board.getmark(x, y) == mb.EMPTY:
                return [mb.board.xy_to_move(x, y)]
    return mb.calc_legal_moves()

@ai_by_score
def ai4s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、真ん中、隅のマスの順に優先的に着手する AI.

    以下のルールで着手を行う
    1. 真ん中のマスが空いていれば、そこに着手 する
    2. 真ん中のマスが空いていなければ、次に四隅のマスを左上から順に調べ、最初に見つかった、空いているマスに着手 する
    3. 四隅も空いていなければ、ランダムなマスに着手 する
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """     
    
    x, y = mb.board.move_to_xy(mb.last_move)
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 10
    elif x % 2 == 0 and y % 2 == 0:
        return 9 - (x + y * 3)
    else:
        return 0

@ai_by_candidate
def ai5(mb_orig:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """勝てるときに勝つ AI.

    以下のルールで着手を行う
    1. 合法手の中で、勝てるマスがあれば、そのマスに着手する
    2. 勝てるマスがなければランダムなマスに着手する
    
    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う

    Returns:
        候補手の一覧を表す list
    """
    
    legal_moves = mb_orig.calc_legal_moves()
    # すべての合法手について繰り返し処理を行う
    for move in legal_moves:
        # mb_orig をコピーし、コピーしたもの対して着手を行う
        mb = deepcopy(mb_orig)
        mb.move(move)
        # 勝利していれば、その合法手を返り値として返す
        if mb.status == mb_orig.turn:
            return [move]
    return legal_moves

@ai_by_score
def ai5s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、勝てるときに勝つ AI.

    以下のルールで着手を行う
    1. 合法手の中で、勝てるマスがあれば、そのマスに着手する
    2. 勝てるマスがなければランダムなマスに着手する
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """  
    
    if mb.status == mb.last_turn:
        return 1
    else:
        return 0

@ai_by_candidate
def ai6(mb_orig:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """勝てるときに勝ち、相手の勝利を阻止する AI.

    以下のルールで着手を行う
    1. 合法手の中で、勝てるマスがあれば、そのマスに着手する
    2. そうでなければ、合法手 を 着手 した 局面 のうち、次 の 相手の手番 で、
       相手が着手 すると 相手が勝利 するマスが 存在すれば 、そこに着手 して 邪魔 をする
    3. 上記のいずれでもなければ ランダム なマスに 着手 する
    
    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う

    Returns:
        候補手の一覧を表す list
    """ 
    
    # mb_orig の合法手の中で、自分が勝利できる合法手があればそこに着手する
    legal_moves = mb_orig.calc_legal_moves()
    # 合法手が 1 つしかない場合は、その合法手を返り値として返す
    if len(legal_moves) == 1:
        return legal_moves
    # 合法手の中で、勝てるマスがあれば、その合法手を返り値として返す
    for move in legal_moves:
        mb = deepcopy(mb_orig)
        mb.move(move)
        if mb.status == mb_orig.turn:
            return [move]
    # 〇 が勝利する合法手が存在しないことが確定した場合は、
    # 現在の局面を相手の手番とみなし、合法手の中で、相手が着手して
    # 勝利するマスがあれば、その合法手を返り値として返す
    for move in legal_moves:
        mb = deepcopy(mb_orig)
        # 現在の局面の手番を入れ替える
        mb.turn = mb.CROSS if mb.turn == mb.CIRCLE else mb.CIRCLE
        enemy_turn = mb.turn
        mb.move(move)
        if mb.status == enemy_turn:
            return [move]
       
    return legal_moves

@ai_by_score
def ai6s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、勝てるときに勝ち、相手の勝利を阻止する AI.

    以下のルールで着手を行う
    1. 合法手の中で、勝てるマスがあれば、そのマスに着手する
    2. そうでなければ、合法手 を 着手 した 局面 のうち、次 の 相手の手番 で、
       相手が着手 すると 相手が勝利 するマスが 存在すれば 、そこに着手 して 邪魔 をする
    3. 上記のいずれでもなければ ランダム なマスに 着手 する
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """   
    
    # 自分が勝利している場合は、評価値として 1 を返す
    if mb.status == mb.last_turn:
        return 1

    markpats = mb.count_markpats()
    # 相手が勝利できる場合は評価値として -1 を返す
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return -1
    # それ以外の場合は評価値として 0 を返す
    else:
        return 0

@ai_by_candidate
def ai7(mb:Marubatsu, debug:bool=False) -> list[tuple[int, int]]:
    """ai3 と ai6 を組み合わせた AI.

    以下のルールで着手を行う
    1. 真ん中のマスに優先的に着手する（ai3）
    2. そうでなければ、ai6 を使って着手を選択する
    
    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う

    Returns:
        候補手の一覧を表す list
    """    
    
    if mb.board.getmark(1, 1) == mb.EMPTY:
        return [mb.board.xy_to_move(1, 1)]
    return ai6(mb, debug=debug, analyze=True)["candidate"]

@ai_by_score
def ai7s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、ai3 と ai6 を組み合わせた AI.

    以下のルールで着手を行う
    1. 真ん中のマスに優先的に着手する（ai3）
    2. そうでなければ、ai6 を使って着手を選択する
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """  

    # 真ん中のマスに着手している場合は、評価値として 2 を返す
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 2

    # 自分が勝利している場合は、評価値として 1 を返す
    if mb.status == mb.last_turn:
        return 1

    markpats = mb.count_markpats()
    # 相手が勝利できる場合は評価値として -1 を返す
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return -1
    # それ以外の場合は評価値として 0 を返す
    else:
        return 0

@ai_by_score
def ai8s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、以下のルールで着手を行う AI.

    以下のルールで着手を行う
    1. 真ん中のマスに優先的に着手する
    2. そうでない場合は、勝てる場合に勝つ
    3. そうでない場合は、相手が勝利できる着手を行わない
    4. そうでない場合は、次の自分の手番で勝利できるように、
       「自 2 敵 0 空 1」が 1 つ以上存在する局面になる着手を行う
    5. そうでない場合はランダムなマスに着手する    
  
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """     

    # 真ん中のマスに着手している場合は、評価値として 3 を返す
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 3

    # 自分が勝利している場合は、評価値として 2 を返す
    if mb.status == mb.last_turn:
        return 2

    markpats = mb.count_markpats()
    # 相手が勝利できる場合は評価値として -1 を返す
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return -1
    # 次の自分の手番で自分が勝利できる場合は評価値として 1 を返す
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] > 0:
        return 1
    # それ以外の場合は評価値として 0 を返す
    else:
        return 0

@ai_by_score
def ai9s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、以下のルールで着手を行う AI.

    以下のルールで着手を行う
    1. 真ん中のマスに優先的に着手する
    2. そうでない場合は、勝てる場合に勝つ
    3. そうでない場合は、相手が勝利できる着手を行わない
    4. そうでない場合は、次 の 自分の手番で必ず勝利できるように、
       「自 2 敵 0 空 1」が 2 つ以上存在する着手を行う
    5. そうでない場合は、次の自分の手番で勝利できるように、
       「自 2 敵 0 空 1」が 1 つ存在する局面になる着手を行う
    6. そうでない場合はランダムなマスに着手する    
  
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """    
    
    # 真ん中のマスに着手している場合は、評価値として 4 を返す
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 4

    # 自分が勝利している場合は、評価値として 3 を返す
    if mb.status == mb.last_turn:
        return 3

    markpats = mb.count_markpats()
    if debug:
        pprint(markpats)
    # 相手が勝利できる場合は評価値として -1 を返す
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return -1
    # 次の自分の手番で自分が必ず勝利できる場合は評価値として 2 を返す
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] >= 2:
        return 2
    # 次の自分の手番で自分が勝利できる場合は評価値として 1 を返す
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] == 1:
        return 1
    # それ以外の場合は評価値として 0 を返す
    else:
        return 0

@ai_by_score
def ai10s(mb:Marubatsu, debug:bool=False) -> float:
    """評価関数を利用したアルゴリズムで、以下のルールで着手を行う AI.

    以下のルールで着手を行う
    1. 真ん中のマスに優先的に着手する
    2. そうでない場合は、勝てる場合に勝つ
    3. そうでない場合は、相手が勝利できる着手を行わない
    4. そうでない場合は、次 の 自分の手番で必ず勝利できるように、
       「自 2 敵 0 空 1」が 2 つ以上存在する着手を行う
    5. そうでない場合は、以下の条件の組み合わせで着手を行う
      5.1. 次の自分の手番で勝利できるように、
          「自 2 敵 0 空 1」が 1 つ存在する局面になる着手を行う
      5.2. 次の自分の手番で有利になるように、
          「自 1 敵 0 空 2」が最も多くなる局面になる着手を行う
    6. そうでない場合はランダムなマスに着手する    
  
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """   
    
    # 真ん中のマスに着手している場合は、評価値として 300 を返す
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 300

    # 自分が勝利している場合は、評価値として 200 を返す
    if mb.status == mb.last_turn:
        return 200

    markpats = mb.count_markpats()
    if debug:
        pprint(markpats)
    # 相手が勝利できる場合は評価値として -100 を返す
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return -100
    # 次の自分の手番で自分が必ず勝利できる場合は評価値として 100 を返す
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] >= 2:
        return 100

    # 評価値の合計を計算する変数を 0 で初期化する
    score = 0        
    # 次の自分の手番で自分が勝利できる場合は評価値に 1 を加算する
    if markpats[Markpat(last_turn=2, turn=0, empty=1)] == 1:
        score += 1
    # 「自 1 敵 0 空 2」の数だけ、評価値を加算する
    score += markpats[Markpat(last_turn=1, turn=0, empty=2)]
    
    # 計算した評価値を返す
    return score

@ai_by_score
def ai11s(mb:Marubatsu, debug:bool=False, score_201:float=2, score_102:float=0.5, score_012:float=-1) -> float:
    """以下のルールで着手を行う AI の評価関数.
   
    以下のルールで着手を行う
    1. 真ん中のマスに優先的に着手する（評価値 300）
    2. そうでない場合は、勝てる場合に勝つ（評価値 200）
    3. そうでない場合は、相手が勝利できる着手を行わない（評価値 -100）
    4. そうでない場合は、次 の 自分の手番で必ず勝利できるように、
       「自 2 敵 0 空 1」が 2 つ以上存在する着手を行う（評価値 100）
    5. そうでない場合は、以下の条件の組み合わせで着手を行う（評価値 は下記の合計）
      5.1. 次の自分の手番で勝利できるように、
          「自 2 敵 0 空 1」が 1 つ存在する局面になる着手を行う（評価値 score_201）
      5.2. 次の自分の手番で有利になるように、
          「自 1 敵 0 空 2」が最も多くなる局面になる着手を行う（評価値 1 つあたり score_102）
      5.3. 次の自分の手番で有利になるように、
          「自 0 敵 1 空 2」が最も少なくなる局面になる着手を行う（評価値 1 つあたり score_012）
    6. そうでない場合はランダムなマスに着手する    
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        score_xxx:
            評価値のパラメータ、詳細は、上記のルールの説明を参照
            
    Returns:
        mb の局面の評価値
    """

    # 真ん中のマスに着手している場合は、評価値として 300 を返す
    if mb.last_move == mb.board.xy_to_move(1, 1):
        return 300

    # 自分が勝利している場合は、評価値として 200 を返す
    if mb.status == mb.last_turn:
        return 200

    markpats = mb.count_markpats()
    if debug:
        pprint(markpats)
    # 相手が勝利できる場合は評価値として -100 を返す
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return -100
    # 次の自分の手番で自分が必ず勝利できる場合は評価値として 100 を返す
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] >= 2:
        return 100

    # 評価値の合計を計算する変数を 0 で初期化する
    score = 0        
    # 次の自分の手番で自分が勝利できる場合は評価値に score_201 を加算する
    if markpats[Markpat(last_turn=2, turn=0, empty=1)] == 1:
        score += score_201
    # 「自 1 敵 0 空 2」1 つあたり score_102 だけ、評価値を加算する
    score += markpats[Markpat(last_turn=1, turn=0, empty=2)] * score_102
    # 「自 0 敵 1 空 2」1 つあたり score_201 だけ、評価値を減算する
    score += markpats[Markpat(last_turn=0, turn=1, empty=2)] * score_012
    
    # 計算した評価値を返す
    return score

@ai_by_score
def ai12s(mb:Marubatsu, debug:bool=False, score_victory:float=300, score_sure_victory:float=200, \
          score_defeat:float=-100, score_special:float=100, score_201:float=2, \
          score_102:float=0.5, score_012:float=-1) -> float:
    """評価関数を利用したアルゴリズムで、以下のルールで着手を行う AI.

    以下のルールで着手を行う
    1. 勝てる場合に勝つ（評価値 score_victory）
    2. そうでない場合は、相手が勝利できる着手を行わない（評価値 score_defeat）
    3. そうでない場合は、次 の 自分の手番で必ず勝利できるように、
       「自 2 敵 0 空 1」が 2 つ以上存在する着手を行う（評価値 score_sure_victory）
    4. そうでない場合は、斜め方向に 〇×〇 が 並び、他の 6 マスが
       空のマスの場合は、いずれかの辺のマスに着手を行う（評価値 score_special）       
    5. そうでない場合は、以下の条件の組み合わせで着手を行う（評価値 は下記の合計）
      5.1. 次の自分の手番で勝利できるように、
          「自 2 敵 0 空 1」が 1 つ存在する局面になる着手を行う（評価値 score_201）
      5.2. 次の自分の手番で有利になるように、
          「自 1 敵 0 空 2」が最も多くなる局面になる着手を行う（評価値 1 つあたり score_102）
      5.3. 次の自分の手番で有利になるように、
          「自 0 敵 1 空 2」が最も少なくなる局面になる着手を行う（評価値 1 つあたり score_012）
    6. そうでない場合はランダムなマスに着手する    
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        score_xxx:
            評価値のパラメータ、詳細は、上記のルールの説明を参照
            
    Returns:
        mb の局面の評価値
    """
     
    # 自分が勝利している場合
    if mb.status == mb.last_turn:
        return score_victory

    markpats = mb.count_markpats()
    if debug:
        pprint(markpats)
    # 相手が勝利できる場合
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return score_defeat
    # 次の自分の手番で自分が必ず勝利できる場合
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] >= 2:
        return score_sure_victory
    
    # 斜め方向に 〇×〇 が並び、いずれかの辺の 1 つのマスのみに × が配置されている場合
    if mb.board.getmark(1, 1) == mb.CROSS and \
        (mb.board.getmark(0, 0) == mb.board.getmark(2, 2) == mb.CIRCLE or \
        mb.board.getmark(2, 0) == mb.board.getmark(0, 2) == mb.CIRCLE) and \
        (mb.board.getmark(1, 0) == mb.CROSS or \
        mb.board.getmark(0, 1) == mb.CROSS or \
        mb.board.getmark(2, 1) == mb.CROSS or \
        mb.board.getmark(1, 2) == mb.CROSS) and \
        mb.move_count == 4:
        return score_special    

    # 評価値の合計を計算する変数を 0 で初期化する
    score = 0        
    # 次の自分の手番で自分が勝利できる場合は評価値に score_201 を加算する
    if markpats[Markpat(last_turn=2, turn=0, empty=1)] == 1:
        score += score_201
    # 「自 1 敵 0 空 2」1 つあたり score_102 だけ、評価値を加算する
    score += markpats[Markpat(last_turn=1, turn=0, empty=2)] * score_102
    # 「自 0 敵 1 空 2」1 つあたり score_201 だけ、評価値を減算する
    score += markpats[Markpat(last_turn=0, turn=1, empty=2)] * score_012
    
    # 計算した評価値を返す
    return score

@ai_by_score
def ai13s(mb:Marubatsu, debug:bool=False, score_victory:float=300, score_sure_victory:float=200, \
          score_defeat:float=-100, score_special:float=100, score_201:float=2, \
          score_102:float=0.5, score_012:float=-1) -> float:
    """評価関数を利用したアルゴリズムで、以下のルールで着手を行う AI.

    以下のルールで着手を行う
    1. 勝てる場合に勝つ（評価値 score_victory）
    2. そうでない場合は、相手が勝利できる着手を行わない（評価値 score_defeat * 「自 0 敵 2 空 1」の数）
    3. そうでない場合は、次 の 自分の手番で必ず勝利できるように、
       「自 2 敵 0 空 1」が 2 つ以上存在する着手を行う（評価値 score_sure_victory）
    4. そうでない場合は、斜め方向に 〇×〇 が 並び、他の 6 マスが
       空のマスの場合は、いずれかの辺のマスに着手を行う（評価値 score_special）       
    5. そうでない場合は、以下の条件の組み合わせで着手を行う（評価値 は下記の合計）
      5.1. 次の自分の手番で勝利できるように、
          「自 2 敵 0 空 1」が 1 つ存在する局面になる着手を行う（評価値 score_201）
      5.2. 次の自分の手番で有利になるように、
          「自 1 敵 0 空 2」が最も多くなる局面になる着手を行う（評価値 1 つあたり score_102）
      5.3. 次の自分の手番で有利になるように、
          「自 0 敵 1 空 2」が最も少なくなる局面になる着手を行う（評価値 1 つあたり score_012）
    6. そうでない場合はランダムなマスに着手する    
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        score_xxx:
            評価値のパラメータ、詳細は、上記のルールの説明を参照
            
    Returns:
        mb の局面の評価値
    """

    # 自分が勝利している場合
    if mb.status == mb.last_turn:
        return score_victory

    markpats = mb.count_markpats()
    if debug:
        pprint(markpats)
    # 相手が勝利できる場合
    if markpats[Markpat(last_turn=0, turn=2, empty=1)] > 0:
        return score_defeat * markpats[Markpat(last_turn=0, turn=2, empty=1)]
    # 次の自分の手番で自分が必ず勝利できる場合
    elif markpats[Markpat(last_turn=2, turn=0, empty=1)] >= 2:
        return score_sure_victory
    
    # 斜め方向に 〇×〇 が並び、いずれかの辺の 1 つのマスのみに × が配置されている場合
    if mb.board.getmark(1, 1) == mb.CROSS and \
        (mb.board.getmark(0, 0) == mb.board.getmark(2, 2) == mb.CIRCLE or \
        mb.board.getmark(2, 0) == mb.board.getmark(0, 2) == mb.CIRCLE) and \
        (mb.board.getmark(1, 0) == mb.CROSS or \
        mb.board.getmark(0, 1) == mb.CROSS or \
        mb.board.getmark(2, 1) == mb.CROSS or \
        mb.board.getmark(1, 2) == mb.CROSS) and \
        mb.move_count == 4:
        return score_special    

    # 評価値の合計を計算する変数を 0 で初期化する
    score = 0        
    # 次の自分の手番で自分が勝利できる場合は評価値に score_201 を加算する
    if markpats[Markpat(last_turn=2, turn=0, empty=1)] == 1:
        score += score_201
    # 「自 1 敵 0 空 2」1 つあたり score_102 だけ、評価値を加算する
    score += markpats[Markpat(last_turn=1, turn=0, empty=2)] * score_102
    # 「自 0 敵 1 空 2」1 つあたり score_201 だけ、評価値を減算する
    score += markpats[Markpat(last_turn=0, turn=1, empty=2)] * score_012
    
    # 計算した評価値を返す
    return score

@ai_by_score
def ai14s(mb:Marubatsu, debug:bool=False, score_victory:float=300, score_sure_victory:float=200, \
          score_defeat:float=-100, score_special:float=100, score_201:float=2, \
          score_102:float=0.5, score_012:float=-1) -> float:
    """評価関数を利用したアルゴリズムで、以下のルールで着手を行う AI.

    以下のルールで着手を行う
    1. 勝てる場合に勝つ（評価値 score_victory）
    2. そうでない場合は、相手が勝利できる着手を行わない（評価値 score_defeat * 「自 0 敵 2 空 1」の数 に、下記の 5 の評価値を加算する）
    3. そうでない場合は、次 の 自分の手番で必ず勝利できるように、
       「自 2 敵 0 空 1」が 2 つ以上存在する着手を行う（評価値 score_sure_victory）
    4. そうでない場合は、斜め方向に 〇×〇 が 並び、他の 6 マスが
       空のマスの場合は、いずれかの辺のマスに着手を行う（評価値 score_special）       
    5. そうでない場合は、以下の条件の組み合わせで着手を行う（評価値 は下記の合計）
      5.1. 次の自分の手番で勝利できるように、
          「自 2 敵 0 空 1」が 1 つ存在する局面になる着手を行う（評価値 score_201）
      5.2. 次の自分の手番で有利になるように、
          「自 1 敵 0 空 2」が最も多くなる局面になる着手を行う（評価値 1 つあたり score_102）
      5.3. 次の自分の手番で有利になるように、
          「自 0 敵 1 空 2」が最も少なくなる局面になる着手を行う（評価値 1 つあたり score_012）
    6. そうでない場合はランダムなマスに着手する    
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        score_xxx:
            評価値のパラメータ、詳細は、上記のルールの説明を参照
            
    Returns:
        mb の局面の評価値
    """
        
    # 評価値の合計を計算する変数を 0 で初期化する
    score = 0        

    # 自分が勝利している場合
    if mb.status == mb.last_turn:
        return score_victory

    markpats = mb.count_markpats()
    if debug:
        pprint(markpats)
    # 相手が勝利できる場合は評価値を加算する
    if markpats[(0, 2, 1)] > 0:
        score = score_defeat * markpats[(0, 2, 1)]
    # 次の自分の手番で自分が必ず勝利できる場合
    elif markpats[(2, 0, 1)] >= 2:
        return score_sure_victory
    
    # 斜め方向に 〇×〇 が並び、いずれかの辺の 1 つのマスのみに × が配置されている場合
    if  mb.move_count == 4 and \
        mb.board.getmark(1, 1) == mb.CROSS and \
        (mb.board.getmark(0, 0) == mb.board.getmark(2, 2) == mb.CIRCLE or \
        mb.board.getmark(2, 0) == mb.board.getmark(0, 2) == mb.CIRCLE) and \
        (mb.board.getmark(1, 0) == mb.CROSS or \
        mb.board.getmark(0, 1) == mb.CROSS or \
        mb.board.getmark(2, 1) == mb.CROSS or \
        mb.board.getmark(1, 2) == mb.CROSS):
        return score_special    

    # 次の自分の手番で自分が勝利できる場合は評価値に score_201 を加算する
    if markpats[(2, 0, 1)] == 1:
        score += score_201
    # 「自 1 敵 0 空 2」1 つあたり score_102 だけ、評価値を加算する
    score += markpats[(1, 0, 2)] * score_102
    # 「自 0 敵 1 空 2」1 つあたり score_201 だけ、評価値を減算する
    score += markpats[(0, 1, 2)] * score_012
    
    # 計算した評価値を返す
    return score

@ai_by_candidate
def ai_gt1(mb:Marubatsu, debug:bool=False, mbtree:Mbtree|None=None) -> list[tuple[int, int]]:
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        mbtree:
            評価値が計算されている Mbtree クラスのインスタンス
            
    Returns:
        候補手の一覧を表す list
    """    

    node = mbtree.root
    for move in mb.records[1:]:
        node = node.children_by_move[move]

    bestmoves = []
    for move, childnode in node.children_by_move.items():
        if node.score == childnode.score:
            bestmoves.append(move)
    return bestmoves

@ai_by_candidate
def ai_gt2(mb:Marubatsu, debug:bool=False, mbtree:Mbtree|None=None) -> list[tuple[int, int]]:
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        mbtree:
            評価値が計算されている Mbtree クラスのインスタンス
            
    Returns:
        候補手の一覧を表す list
    """
    
    node = mbtree.root
    for move in mb.records[1:]:
        node = node.children_by_move[move]

    return node.bestmoves

@ai_by_candidate
def ai_gt3(mb:Marubatsu, debug:bool=False, mbtree:Mbtree|None=None) -> list[tuple[int, int]]:
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        mbtree:
            評価値が計算されている Mbtree クラスのインスタンス
            
    Returns:
        候補手の一覧を表す list
    """

    node = mbtree.nodelist_by_mb[tuple(mb.records)]
    return node.bestmoves

@ai_by_candidate
def ai_gt4(mb:Marubatsu, debug:bool=False, mbtree:Mbtree|None=None) -> list[tuple[int, int]]:
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        mbtree:
            評価値が計算されている Mbtree クラスのインスタンス
            
    Returns:
        候補手の一覧を表す list
    """
    
    return mbtree.bestmoves_by_mb[tuple(mb.records)]

@ai_by_candidate
def ai_gt5(mb:Marubatsu, debug:bool=False, bestmoves:dict[tuple, list[tuple[int, int]]]|None=None) -> list[tuple[int, int]]:
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        bestmoves:
            局面の棋譜を表す Marubatsu クラスの `records` 属性をキーとし、
            そのキーの値にその局面の最善手の一覧を記録する dict
            
    Returns:
        候補手の一覧を表す list
    """
    
    return choice(bestmoves[tuple(mb.records)])

@ai_by_candidate
def ai_gt6(mb:Marubatsu, debug:bool=False, bestmoves_by_board:dict[str, list[tuple[int, int]]]|None=None) -> list[tuple[int, int]]:
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    ai_by_candidate のデコレーターでデコレートするので、
    ai_by_candidate の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        bestmoves_by_board:
            局面のゲーム盤の状態を Marubatsu クラスの `board` 属性を文字列に変換したものをキーとし、
            そのキーの値にその局面の最善手の一覧を記録する dict
                        
    Returns:
        候補手の一覧を表す list
    """
    
    return bestmoves_by_board[mb.board_to_str()]

def ai_gt7(mborig:Marubatsu, debug:bool=False, bestmoves_and_score_by_board:dict=None, rand:bool=True, analyze:bool=False):
    """評価が計算されたゲーム木を使って最善手を選択する強解決の AI.

    Args:
        mborig: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        bestmoves_and_score_by_board:
            局面のゲーム盤の状態を Marubatsu クラスの `board` 属性を文字列に変換したものをキーとし、
            そのキーの値にその局面の最善手の一覧とそれぞれの合法種に着手を行った局面の評価値の一覧を記録する dict
        rand:
            True の場合は、最善手の中からランダムで着手を選択する
            False の場合は、先頭の最善手の着手を選択する
        analyze:
            False の場合に、着手する座標を表す tuple を返す
            True の場合に、候補手の一覧と、それぞれの合法手に着手した場合の評価値を
            表す下記の dict を返す
                candidate: 
                    候補手の一覧を表す list
                score_by_move: 
                    合法手をキーとし、そのキーの値に合法手を着手した場合の
                    評価値を代入した dict                        

    Returns:
        候補手の一覧を表す list など。詳細は Args を参照
    """

    candidate = bestmoves_and_score_by_board[mborig.board_to_str()]["bestmoves"]
    dprint(debug, "candidate", candidate)
    if analyze:
        legal_moves = mborig.calc_legal_moves()
        score_by_move = {}
        for move in legal_moves:
            mb = deepcopy(mborig)
            mb.move(move)
            score_by_move[move] = bestmoves_and_score_by_board[mb.board_to_str()]["score"]
        dprint(debug, "score_by_move", score_by_move) 
        return {
            "candidate": candidate, 
            "score_by_move": score_by_move
        }
    else:
        if rand:
            x, y = choice(candidate)
        else:
            x, y = candidate[0]
        return mborig.board.xy_to_move(x, y)
        
@ai_by_score
def ai_mmdfs(mb:Marubatsu, debug:bool=False) -> float:
    """ミニマックス法で評価値を動的に計算する強解決の AI
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
    
    count = 0
    def mm_search(mborig):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        legal_moves = mborig.calc_legal_moves()
        score_list = []
        for move in legal_moves:
            mb = deepcopy(mborig)
            mb.move(move)
            score_list.append(mm_search(mb))
        if mborig.turn == mborig.CIRCLE:
            return max(score_list)
        else:
            return min(score_list)
    
    score = mm_search(mb)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_mmdfs_tt(mb:Marubatsu, debug:bool=False, tt:dict|None=None, shortest_victory:bool=False) -> float:
    """置換表を利用したミニマックス法で評価値を動的に計算する強解決の AI
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する
        debug:
            True の場合にデバッグ表示を行う
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
            
    Returns:
        mb の局面の評価値
    """
    
    count = 0
    def mm_search(mborig, tt):
        nonlocal count
        count += 1

        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        if hashable in tt:
            return tt[hashable]
        
        legal_moves = mborig.calc_legal_moves()
        score_list = []
        for move in legal_moves:
            mb = deepcopy(mborig)
            mb.move(move)
            score_list.append(mm_search(mb, tt))
        if mborig.turn == mborig.CIRCLE:
            score = max(score_list)
        else:
            score = min(score_list)
            
        hashables = mborig.board.calc_same_hashables()
        for hashable in hashables:
            tt[hashable] = score
        return score
    
    if tt is None:
        tt = {}
    score = mm_search(mb, tt)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs(mb:Marubatsu, debug:bool=False) -> float:   
    """アルファベータ法で評価値を動的に計算する強解決の AI
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
        
    count = 0
    def ab_search(mborig, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = ab_search(mb, alpha, beta)
                if score >= beta:
                    return score
                alpha = max(alpha, score)
            return alpha
        else:
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = ab_search(mb, alpha, beta)
                if score <= alpha:
                    return score
                beta = min(beta, score)   
            return beta
                
    score = ab_search(mb)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs2(mb:Marubatsu, debug:bool=False) -> float: 
    """アルファベータ法で評価値を動的に計算する強解決の AI
      
    fail low と fail high の場合に子ノードの評価値の最小値（最大値）を
    計算する点が ai_abs と異なる
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
          
    count = 0
    def ab_search(mborig, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, alpha, beta))
                if score >= beta:
                    return score
                alpha = max(alpha, score)
            return score
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, alpha, beta))
                if score <= alpha:
                    return score
                beta = min(beta, score)   
            return score
                
    score = ab_search(mb)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs3(mb:Marubatsu, debug:bool=False) -> float:   
    """アルファベータ法で評価値を動的に計算する強解決の AI
      
    ルートノードの α 値と β 値の初期値を評価値の最小値と最大値とした点が ai_abs2 と異なる
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
    
    count = 0
    def ab_search(mborig, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, alpha, beta))
                if score >= beta:
                    return score
                alpha = max(alpha, score)
            return score
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, alpha, beta))
                if score <= alpha:
                    return score
                beta = min(beta, score)   
            return score
                
    score = ab_search(mb, -1, 1)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs_tt(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False) -> float:   
    """局面、α 値、β 値の初期値をキーとする置換表を利用したアルファベータ法で評価値を動的に計算する強解決の AI
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
            
    Returns:
        mb の局面の評価値
    """
             
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        key = (hashable, alpha, beta)
        if key in tt:
            return tt[key]

        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = ab_search(mb, tt, alpha, beta)
                if score >= beta:
                    alpha = score
                    break
                alpha = max(alpha, score)
            score = alpha
        else:
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = ab_search(mb, tt, alpha, beta)
                if score <= alpha:
                    beta = score
                    break
                beta = min(beta, score)   
            score = beta
            
        hashables = mborig.board.calc_same_hashables()
        _, alpha, beta = key
        for hashable in hashables:
            tt[(hashable, alpha, beta)] = score
        return score
                
    score = ab_search(mb, {})
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs_tt2(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False) -> float:   
    """ミニマックス値の下界と上界を記録した置換表を利用したアルファベータ法で評価値を動的に計算する強解決の AI
      
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する   
                     
    Returns:
        mb の局面の評価値
    """
    
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        if hashable in tt:
            lower_bound, upper_bound = tt[hashable]
            if lower_bound == upper_bound:
                return lower_bound
            elif upper_bound <= alpha:
                return upper_bound
            elif beta <= lower_bound:
                return lower_bound
            else:
                alpha = max(alpha, lower_bound)
                beta = min(beta, upper_bound)
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, tt, alpha, beta))
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, tt, alpha, beta))
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        hashables = mborig.board.calc_same_hashables()
        if score <= alphaorig:
            lower_bound = float("-inf")
            upper_bound = score
        elif score < betaorig:
            lower_bound = score
            upper_bound = score
        else:
            lower_bound = score
            upper_bound = float("inf")
        for hashable in hashables:
            tt[hashable] = (lower_bound, upper_bound)
        return score
                
    score = ab_search(mb, {})
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs_tt3(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False) -> float:   
    """ミニマックス値の下界と上界を記録した置換表を利用したアルファベータ法で評価値を動的に計算する強解決の AI
    
    ai_abs_tt2 との違いは、置換表に下界と上界を記録処理を改良した点である
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する 
                       
    Returns:
        mb の局面の評価値
    """
     
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        if hashable in tt:
            lower_bound, upper_bound = tt[hashable]
            if lower_bound == upper_bound:
                return lower_bound
            elif upper_bound <= alpha:
                return upper_bound
            elif beta <= lower_bound:
                return lower_bound
            else:
                alpha = max(alpha, lower_bound)
                beta = min(beta, upper_bound)
        else:
            lower_bound = float("-inf")
            upper_bound = float("inf")
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, tt, alpha, beta))
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, tt, alpha, beta))
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        hashables = mborig.board.calc_same_hashables()
        if score <= alphaorig:
            upper_bound = score
        elif score < betaorig:
            lower_bound = score
            upper_bound = score
        else:
            lower_bound = score
        for hashable in hashables:
            tt[hashable] = (lower_bound, upper_bound)
        return score
                
    score = ab_search(mb, {})
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_abs_tt4(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False) -> float:   
    """ミニマックス値の下界と上界を記録した置換表を利用したアルファベータ法で評価値を動的に計算する強解決の AI
    
    ai_abs_tt3 との違いは、ルートノードの α 値と β 値の初期値を評価値の最小値と最大値に変更した点である
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する
                      
    Returns:
        mb の局面の評価値
    """
       
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        if hashable in tt:
            lower_bound, upper_bound = tt[hashable]
            if lower_bound == upper_bound:
                return lower_bound
            elif upper_bound <= alpha:
                return upper_bound
            elif beta <= lower_bound:
                return lower_bound
            else:
                alpha = max(alpha, lower_bound)
                beta = min(beta, upper_bound)
        else:
            lower_bound = min_score
            upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, tt, alpha, beta))
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, tt, alpha, beta))
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        hashables = mborig.board.calc_same_hashables()
        if score <= alphaorig:
            upper_bound = score
        elif score < betaorig:
            lower_bound = score
            upper_bound = score
        else:
            lower_bound = score
        for hashable in hashables:
            tt[hashable] = (lower_bound, upper_bound)
        return score
                
    min_score = -2 if shortest_victory else -1
    max_score = 3 if shortest_victory else 1

    score = ab_search(mb, {}, alpha=min_score, beta=max_score)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_nws_3score(mb:Marubatsu, debug:bool=False) -> float:
    """null window search で 3 つの評価値を計算する場合の評価値を動的に計算する強解決の AI
    
    以下の条件で計算を行う
    最短の勝利を目指さない評価値を計算する（-1, 0, 1 の 3 種類）
    mb の評価値を計算する際の α 値と β 値の初期値を評価値の最小値と最大値とする
    null window search でウィンドウ幅を 0 とする
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する            
    Returns:
        mb の局面の評価値
    """
    
    count = 0
    def ab_search(mborig, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, alpha, beta))
                if score > beta:
                    return score
                alpha = max(alpha, score)
            return score
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, alpha, beta))
                if score < alpha:
                    return score
                beta = min(beta, score)   
            return score
                
    score = ab_search(mb, 0, 0)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_nws_3score2(mb:Marubatsu, debug:bool=False) -> float:
    """null window search で 3 つの評価値を計算する場合の評価値を動的に計算する強解決の AI
    
    以下の条件で計算を行う
    最短の勝利を目指さない評価値を計算する（-1, 0, 1 の 3 種類）
    mb の評価値を計算する際の α 値と β 値の初期値を評価値の最小値と最大値とする
    null window search でウィンドウ幅を 1 とする点が ai_nws_3score と異なる
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する            
    Returns:
        mb の局面の評価値
    """
    
    count = 0
    def ab_search(mborig, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, alpha, beta))
                if score >= beta:
                    return score
                alpha = max(alpha, score)
            return score
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, alpha, beta))
                if score <= alpha:
                    return score
                beta = min(beta, score)   
            return score
                
    score = ab_search(mb, -0.5, 0.5)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_score
def ai_nws_3score_tt(mb:Marubatsu, debug:bool=False) -> float:
    """置換表を利用した null window search で 3 つの評価値を計算する場合の評価値を動的に計算する強解決の AI
    
    以下の条件で計算を行う
    最短の勝利を目指さない評価値を計算する（-1, 0, 1 の 3 種類）
    mb の評価値を計算する際の α 値と β 値の初期値を評価値の最小値と最大値とする
    置換表を利用する
    null window search でウィンドウ幅を 0.1 とする点と置換表を利用する点が ai_nws_3score2 と異なる
    
    ai_by_score のデコレーターでデコレートするので、
    ai_by_score の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する            
    Returns:
        mb の局面の評価値
    """    
     
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return 1
        elif mborig.status == mborig.CROSS:
            return -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        if hashable in tt:
            lower_bound, upper_bound = tt[hashable]
            if lower_bound == upper_bound:
                return lower_bound
            elif upper_bound <= alpha:
                return upper_bound
            elif beta <= lower_bound:
                return lower_bound
            else:
                alpha = max(alpha, lower_bound)
                beta = min(beta, upper_bound)
        else:
            lower_bound = min_score
            upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, tt, alpha, beta))
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, tt, alpha, beta))
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        hashables = mborig.board.calc_same_hashables()
        if score <= alphaorig:
            upper_bound = score
        elif score < betaorig:
            lower_bound = score
            upper_bound = score
        else:
            lower_bound = score
        for hashable in hashables:
            tt[hashable] = (lower_bound, upper_bound)
        return score
                
    min_score = -1
    max_score = 1

    score = ab_search(mb, {}, alpha=-0.05, beta=0.05)
    dprint(debug, "count =", count)
    if mb.turn == mb.CIRCLE:
        score *= -1
    return score

@ai_by_mmscore
def ai_mmdfs_all(mb:Marubatsu, debug:bool=False, use_tt:bool=False,
                 tt:dict|None=None, shortest_victory:bool=False) -> tuple[float, int]:
    """置換表を利用したミニマックス法で評価値を動的に計算する強解決の AI
      
    ai_by_mmscore のデコレーターでデコレートするので、
    ai_by_mmscore の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する
        debug:
            True の場合にデバッグ表示を行う
        use_tt:
            True の場合に置換表を利用する
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
            
    Returns:
        (mb の局面の評価値, 計算したノードの数) という tuple
    """
    
    count = 0
    def mm_search(mborig, tt):
        nonlocal count
        count += 1

        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        hashable = mborig.board_to_hashable()
        if use_tt and hashable in tt:
            return tt[hashable]
        
        legal_moves = mborig.calc_legal_moves()
        score_list = []
        for move in legal_moves:
            mb = deepcopy(mborig)
            mb.move(move)
            score_list.append(mm_search(mb, tt))
        if mborig.turn == mborig.CIRCLE:
            score = max(score_list)
        else:
            score = min(score_list)
            
        if use_tt:
            hashables = mborig.board.calc_same_hashables()
            for hashable in hashables:
                tt[hashable] = score
        return score
    
    if tt is None:
        tt = {}
    score = mm_search(mb, tt)
    dprint(debug, "count =", count)
    return score, count

@ai_by_mmscore
def ai_abs_all(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False,
               init_ab:bool=False, use_tt:bool=False, tt:None|dict=None, ai_for_mo=None,
               params:dict={}, sort_allnodes:bool=False) -> tuple[float, int]:    
    """様々な設定で αβ 法で評価値を計算する強解決の AI
    
    評価値を計算したノードの数を返す機能も持つ
    
    ai_by_mmscore のデコレーターでデコレートするので、
    ai_by_mmscore の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する
        init_ab:
            True の場合にルートノードの α 値と β 値の初期値を
            評価値の最小値と最大値に設定する
        use_tt:
            True の場合に置換表を利用する
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
        ai_for_mo:
            move ordering で並べ替えを行うための AI の関数
            None の場合は move ordering を行わない
        params:
            ai_for_mo で利用するパラメータ
        sort_allnodes:
            move ordering ですべての子ノードを並べ替える
        
    Returns:
        (mb の局面の評価値, 計算したノードの数) という tuple
    """     
        
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        if use_tt:
            hashable = mborig.board_to_hashable()
            if hashable in tt:
                lower_bound, upper_bound = tt[hashable]
                if lower_bound == upper_bound:
                    return lower_bound
                elif upper_bound <= alpha:
                    return upper_bound
                elif beta <= lower_bound:
                    return lower_bound
                else:
                    alpha = max(alpha, lower_bound)
                    beta = min(beta, upper_bound)
            else:
                lower_bound = min_score
                upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if ai_for_mo is not None:
            if sort_allnodes:
                score_by_move = ai_for_mo(mborig, analyze=True, **params)["score_by_move"]
                score_by_move_list = sorted(score_by_move.items(), key=lambda x:x[1], reverse=True)
                legal_moves = [x[0] for x in score_by_move_list]
            else:
                legal_moves = mborig.calc_legal_moves()
                bestmove = ai_for_mo(mborig, rand=False, **params)
                index = legal_moves.index(bestmove)
                legal_moves[0], legal_moves[index] = legal_moves[index], legal_moves[0]
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, tt, alpha, beta))
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, tt, alpha, beta))
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        if use_tt:
            hashables = mborig.board.calc_same_hashables()
            if score <= alphaorig:
                upper_bound = score
            elif score < betaorig:
                lower_bound = score
                upper_bound = score
            else:
                lower_bound = score
            for hashable in hashables:
                tt[hashable] = (lower_bound, upper_bound)
        return score
                
    min_score = -2 if shortest_victory else -1
    max_score = 3 if shortest_victory else 1
    alpha = min_score if init_ab else float("-inf")
    beta = max_score if init_ab else float("inf")

    if tt is None:
        tt = {}
    score = ab_search(mb, tt=tt, alpha=alpha, beta=beta)
    dprint(debug, "count =", count)
    return score, count

@ai_by_mmscore
def ai_scout(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False,
             init_ab:bool=False, use_tt:bool=False, tt:None|dict=None, ai_for_mo=None,
             params:dict={}, sort_allnodes:bool=False) -> tuple[float, int]:        
    """様々な設定でスカウト法で評価値を計算する強解決の AI
    
    評価値を計算したノードの数を返す機能も持つ
    
    ai_by_mmscore のデコレーターでデコレートするので、
    ai_by_mmscore の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する
        init_ab:
            True の場合にルートノードの α 値と β 値の初期値を
            評価値の最小値と最大値に設定する
        use_tt:
            True の場合に置換表を利用する
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
        ai_for_mo:
            move ordering で並べ替えを行うための AI の関数
            None の場合は move ordering を行わない
        params:
            ai_for_mo で利用するパラメータ
        sort_allnodes:
            move ordering ですべての子ノードを並べ替える
        
    Returns:
        (mb の局面の評価値, 計算したノードの数) という tuple    """    
    
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        if use_tt:
            hashable = mborig.board_to_hashable()
            if hashable in tt:
                lower_bound, upper_bound = tt[hashable]
                if lower_bound == upper_bound:
                    return lower_bound
                elif upper_bound <= alpha:
                    return upper_bound
                elif beta <= lower_bound:
                    return lower_bound
                else:
                    alpha = max(alpha, lower_bound)
                    beta = min(beta, upper_bound)
            else:
                lower_bound = min_score
                upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if ai_for_mo is not None:
            if sort_allnodes:
                score_by_move = ai_for_mo(mborig, analyze=True, **params)["score_by_move"]
                score_by_move_list = sorted(score_by_move.items(), key=lambda x:x[1], reverse=True)
                legal_moves = [x[0] for x in score_by_move_list]
            else:
                legal_moves = mborig.calc_legal_moves()
                bestmove = ai_for_mo(mborig, rand=False, **params)
                index = legal_moves.index(bestmove)
                legal_moves[0], legal_moves[index] = legal_moves[index], legal_moves[0]

        if mborig.turn == mborig.CIRCLE:
            move = legal_moves[0]
            mb = deepcopy(mborig)
            mb.move(move)
            score = ab_search(mb, tt, alpha, beta)
            alpha = max(alpha, score)
            if score < beta:
                for move in legal_moves[1:]:
                    mb = deepcopy(mborig)
                    mb.move(move)
                    score = max(score, ab_search(mb, tt, alpha, alpha + 1))
                    if score >= beta:
                        break
                    elif score > alpha:
                        score = max(score, ab_search(mb, tt, alpha, beta))
                        if score >= beta:
                            break
                        alpha = max(alpha, score)
        else:
            move = legal_moves[0]
            mb = deepcopy(mborig)
            mb.move(move)
            score = ab_search(mb, tt, alpha, beta)
            beta = min(beta, score)
            if score > alpha:
                for move in legal_moves[1:]:
                    mb = deepcopy(mborig)
                    mb.move(move)
                    score = min(score, ab_search(mb, tt, beta - 1, beta))
                    if score <= alpha:
                        break
                    elif score < beta:
                        score = min(score, ab_search(mb, tt, alpha, beta))
                        if score <= alpha:
                            break
                        beta = min(beta, score)   
            
        if use_tt:
            hashables = mborig.board.calc_same_hashables()
            if score <= alphaorig:
                upper_bound = score
            elif score < betaorig:
                lower_bound = score
                upper_bound = score
            else:
                lower_bound = score
            for hashable in hashables:
                tt[hashable] = (lower_bound, upper_bound)
        return score
                
    min_score = -2 if shortest_victory else -1
    max_score = 3 if shortest_victory else 1
    alpha = min_score if init_ab else float("-inf")
    beta = max_score if init_ab else float("inf")

    if tt is None:
        tt = {}
    score = ab_search(mb, tt=tt, alpha=alpha, beta=beta)
    dprint(debug, "count =", count)
    return score, count

@ai_by_mmscore
def ai_mtdf(mb:Marubatsu, debug:bool=False, shortest_victory:bool=False,
             init_ab:bool=False, use_tt:bool=False, tt:None|dict=None, f:float=0,
             ai_for_mo=None, params:dict={}, sort_allnodes:bool=False) -> tuple[float, int]:        
    """様々な設定で MTD(f) 法で評価値を計算する強解決の AI
    
    評価値を計算したノードの数を返す機能も持つ
    
    ai_by_mmscore のデコレーターでデコレートするので、
    ai_by_mmscore の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        shortest_victory:
            True の場合に最短の勝利を考慮した評価値を計算する
        init_ab:
            True の場合にルートノードの α 値と β 値の初期値を
            評価値の最小値と最大値に設定する
        use_tt:
            True の場合に置換表を利用する
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
        f:
            mb の評価値の推定値を表す整数
        ai_for_mo:
            move ordering で並べ替えを行うための AI の関数
            None の場合は move ordering を行わない
        params:
            ai_for_mo で利用するパラメータ
        sort_allnodes:
            move ordering ですべての子ノードを並べ替える

    Returns:
        (mb の局面の評価値, 計算したノードの数) という tuple
    """    
    
    count = 0
    def ab_search(mborig, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        count += 1
        if mborig.status == mborig.CIRCLE:
            return (11 - mborig.move_count) / 2 if shortest_victory else 1
        elif mborig.status == mborig.CROSS:
            return (mborig.move_count - 10) / 2 if shortest_victory else -1
        elif mborig.status == mborig.DRAW:
            return 0
        
        if use_tt:
            hashable = mborig.board_to_hashable()
            if hashable in tt:
                lower_bound, upper_bound = tt[hashable]
                if lower_bound == upper_bound:
                    return lower_bound
                elif upper_bound <= alpha:
                    return upper_bound
                elif beta <= lower_bound:
                    return lower_bound
                else:
                    alpha = max(alpha, lower_bound)
                    beta = min(beta, upper_bound)
            else:
                lower_bound = min_score
                upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if ai_for_mo is not None:
            if sort_allnodes:
                score_by_move = ai_for_mo(mborig, analyze=True, **params)["score_by_move"]
                score_by_move_list = sorted(score_by_move.items(), key=lambda x:x[1], reverse=True)
                legal_moves = [x[0] for x in score_by_move_list]
            else:
                legal_moves = mborig.calc_legal_moves()
                bestmove = ai_for_mo(mborig, rand=False, **params)
                index = legal_moves.index(bestmove)
                legal_moves[0], legal_moves[index] = legal_moves[index], legal_moves[0]
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = max(score, ab_search(mb, tt, alpha, beta))
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mb = deepcopy(mborig)
                mb.move(move)
                score = min(score, ab_search(mb, tt, alpha, beta))
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        if use_tt:
            hashables = mborig.board.calc_same_hashables()
            if score <= alphaorig:
                upper_bound = score
            elif score < betaorig:
                lower_bound = score
                upper_bound = score
            else:
                lower_bound = score
            for hashable in hashables:
                tt[hashable] = (lower_bound, upper_bound)
        return score
                
    min_score = -2 if shortest_victory else -1
    max_score = 3 if shortest_victory else 1
    lbound = min_score if init_ab else float("-inf")
    ubound = max_score if init_ab else float("inf")

    if tt is None:
        tt = {}
    dprint(debug, "      count | ウィンドウ | αβ 値 |      type |    MM の範囲")
    while lbound != ubound:
        beta = f + 1 if lbound == f else f
        prevcount = count
        f = ab_search(mb, tt, alpha=beta - 1, beta=beta)
        if f >= beta:
            lbound = f
            type = "fail high"
        else:
            ubound = f
            type = "fail low "
        dprint(debug, f"{count - prevcount:5.0f}/{count:5.0f} |  ({beta - 1:2.0f}, {beta:2.0f}) |    {f:2.0f} | {type} | [{lbound:4.0f}, {ubound:4.0f}]")
 
    score = f
    dprint(debug, "count =", count)           
    return score, count

@ai_by_mmscore
def ai_abs_dls(mb:Marubatsu, debug:bool=False, timelimit_pc:float|None=None, maxdepth:int=1,
               eval_func=None, eval_params:dict={}, use_tt:bool=False,
               tt:dict|None=None, tt_for_mo:dict|None=None) -> tuple[float, int]:
    """様々な設定で αβ 法をベースとした深さ制限探索で評価値を計算する強解決の AI
    
    評価値を計算したノードの数を返す機能も持つ
    
    ai_by_mmscore のデコレーターでデコレートするので、
    ai_by_mmscore の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        timelimit_pc:
            制限時間を表すパフォーマンスカウンターの値
            time.perf_counter() がこの値以上になった場合に RuntimeError 例外を発生させる
            None の場合は制限時間がないものと計算する
        maxdepth:
            深さの上限を表す整数値
        eval_func:
            深さ制限探索で利用するミニマックス値を計算する性的評価関数
        eval_params:
            eval_func を呼び出す際に記述する実引数を表す dict
        use_tt:
            True の場合に置換表を利用する
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
        tt_for_mo:
            move ordering を行うために利用する局面の最善手が記録された置換表
            None の場合は move ordering を行わない
        
    Returns:
        (mb の局面の評価値, 計算したノードの数) という tuple
    """     
    
    count = 0
    def ab_search(mborig, depth, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        if timelimit_pc is not None and perf_counter() >= timelimit_pc:
            raise RuntimeError("time out")
        
        count += 1
        if mborig.status != mborig.PLAYING or depth == maxdepth:
            return eval_func(mborig, calc_score=True, **eval_params)
        
        if use_tt:
            hashable = mborig.board_to_hashable()
            if hashable in tt:
                lower_bound, upper_bound, _ = tt[hashable]
                if lower_bound == upper_bound:
                    return lower_bound
                elif upper_bound <= alpha:
                    return upper_bound
                elif beta <= lower_bound:
                    return lower_bound
                else:
                    alpha = max(alpha, lower_bound)
                    beta = min(beta, upper_bound)
            else:
                lower_bound = min_score
                upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if tt_for_mo is not None:
            if not use_tt:            
                hashable = mborig.board_to_hashable()
            if hashable in tt_for_mo:
                _, _, bestmove = tt_for_mo[hashable]
                index = legal_moves.index(bestmove)
                legal_moves[0], legal_moves[index] = legal_moves[index], legal_moves[0]        
        if mborig.turn == mborig.CIRCLE:
            score = float("-inf")
            for move in legal_moves:
                mborig.move(move)
                abscore = ab_search(mborig, depth + 1, tt, alpha, beta)
                mborig.unmove()
                if abscore > score:
                    bestmove = move
                score = max(score, abscore)
                if score >= beta:
                    break
                alpha = max(alpha, score)
        else:
            score = float("inf")
            for move in legal_moves:
                mborig.move(move)
                abscore = ab_search(mborig, depth + 1, tt, alpha, beta)
                mborig.unmove()
                if abscore < score:
                    bestmove = move
                score = min(score, abscore)
                if score <= alpha:
                    break
                beta = min(beta, score)   
            
        if use_tt:
            hashables = mborig.board.calc_same_hashables(bestmove)
            if score <= alphaorig:
                upper_bound = score
            elif score < betaorig:
                lower_bound = score
                upper_bound = score
            else:
                lower_bound = score
            for hashable, move in hashables.items():
                tt[hashable] = (lower_bound, upper_bound, move)
        return score
                
    min_score = float("-inf")
    max_score = float("inf")
    
    if tt is None:
        tt = {}
    score = ab_search(mb, depth=0, tt=tt, alpha=min_score, beta=max_score)
    dprint(debug, "count =", count)
    return score, count

def ai_ab_iddfs(mb:Marubatsu, debug:bool=False, timelimit:float=10, eval_func=None,
                eval_params:dict={}, use_tt:bool=True, share_tt:bool=True,
                analyze:bool=False, moveordering:bool=True) -> tuple[int, int]|list:
    """αβ 法で反復深化で着手を選択する AI
    
    αβ 法の計算は ai_abs_dls を利用して行う
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        timelimit:
            反復進化の制限時間を表す秒数
        eval_func:
            深さ制限探索で利用するミニマックス値を計算する性的評価関数
        eval_params:
            eval_func を呼び出す際に記述する実引数を表す dict
        use_tt:
            True の場合に置換表を利用する
        share_tt:
            True の場合に置換表を共有する
        analyze:
            True の場合に `analyze=True` を実引数に記述して ai_abs_dls を呼び出す
        moveordering:
            True の場合に直前の深さ制限探索の結果を利用した move ordering を行う
        
    Returns:
        analyze が False の場合は計算した最善手
        analyze が True の場合は反復進化で計算を行った深さ制限探索の返り値を要素とした list
    """     
    
    starttime = perf_counter()
    timelimit_pc = starttime + timelimit
    if moveordering:
        use_tt = True
        share_tt = True
        tt_for_mo = {}
    else:
        tt_for_mo = None
    bestmove = mb.calc_legal_moves()[0]
    totalcount = 0
    resultlist = []
    for maxdepth in range(9 - mb.move_count):
        try:
            result = ai_abs_dls(mb, maxdepth=maxdepth, timelimit_pc=timelimit_pc,
                                eval_func=eval_func, eval_params=eval_params,
                                use_tt=use_tt, share_tt=share_tt,
                                analyze=analyze or moveordering, tt_for_mo=tt_for_mo)
        except RuntimeError:
            dprint(debug, "time out")
            break
        if moveordering:
            tt_for_mo = result["tt"]
        totaltime = perf_counter() - starttime
        resultlist.append(result)
        if analyze or moveordering:
            candidate = result["candidate"]
            bestmove = result["bestmove"]
            count = result["count"]
            time = result["time"]
            totalcount += count
            dprint(debug, f"maxdepth: {maxdepth}, time: {time:6.2f}/{totaltime:6.2f} ms, count {count:5}/{totalcount:5}, bestmove: {bestmove}, candidate: {candidate}")
        else:
            bestmove = result
            dprint(debug, f"maxdepth: {maxdepth}, time: {totaltime:6.2f} ms, bestmove: {bestmove}")
    dprint(debug, f"totaltime: {perf_counter() - starttime: 6.2f} ms")
    if analyze:
        return resultlist
    else:
        return bestmove
    
@ai_by_mmscore
def ai_pvs_dls(mb:Marubatsu, debug:bool=False, timelimit_pc:float|None=None, maxdepth:int=1, eval_func=None, eval_params:dict={},
           tt:dict|None=None, tt_for_mo:dict|None=None) -> tuple[float, int]:

    """様々な設定で PVS をベースとした深さ制限探索で評価値を計算する強解決の AI
    
    評価値を計算したノードの数を返す機能も持つ
    
    ai_by_mmscore のデコレーターでデコレートするので、
    ai_by_mmscore の仮引数も利用できる

    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        timelimit_pc:
            制限時間を表すパフォーマンスカウンターの値
            time.perf_counter() がこの値以上になった場合に RuntimeError 例外を発生させる
            None の場合は制限時間がないものと計算する
        maxdepth:
            深さの上限を表す整数値
        eval_func:
            深さ制限探索で利用するミニマックス値を計算する性的評価関数
        eval_params:
            eval_func を呼び出す際に記述する実引数を表す dict
        tt:
            利用する置換表のデータを表す dict。None の場合は空の dict が利用される
        tt_for_mo:
            move ordering を行うために利用する局面の最善手が記録された置換表
            None の場合は move ordering を行わない
        
    Returns:
        (mb の局面の評価値, 計算したノードの数) という tuple
    """         
    
    count = 0
    def ab_search(mborig, depth, tt, alpha=float("-inf"), beta=float("inf")):
        nonlocal count
        if timelimit_pc is not None and perf_counter() >= timelimit_pc:
            raise RuntimeError("time out")
        
        count += 1
        if mborig.status != mborig.PLAYING or depth == maxdepth:
            return eval_func(mborig, calc_score=True, **eval_params)
        
        hashable = mborig.board_to_hashable()
        if hashable in tt:
            lower_bound, upper_bound, _ = tt[hashable]
            if lower_bound == upper_bound:
                return lower_bound
            elif upper_bound <= alpha:
                return upper_bound
            elif beta <= lower_bound:
                return lower_bound
            else:
                alpha = max(alpha, lower_bound)
                beta = min(beta, upper_bound)
        else:
            lower_bound = min_score
            upper_bound = max_score
        
        alphaorig = alpha
        betaorig = beta

        legal_moves = mborig.calc_legal_moves()
        if tt_for_mo is not None:
            if hashable in tt_for_mo:
                _, _, bestmove = tt_for_mo[hashable]
                index = legal_moves.index(bestmove)
                legal_moves[0], legal_moves[index] = legal_moves[index], legal_moves[0]
        if mborig.turn == mborig.CIRCLE:
            move = legal_moves[0]
            mborig.move(move)
            score = ab_search(mborig, depth + 1, tt, alpha, beta)
            mborig.unmove()
            alpha = max(alpha, score)
            bestmove = move
            if score < beta:
                for move in legal_moves[1:]:
                    mborig.move(move)
                    abscore = ab_search(mborig, depth + 1, tt, alpha, alpha + 1)
                    if abscore > score:
                        bestmove = move
                    score = max(score, abscore)
                    if score >= beta:
                        mborig.unmove()
                        break
                    elif score > alpha:
                        abscore = ab_search(mborig, depth + 1, tt, alpha, beta)
                        mborig.unmove()
                        if abscore > score:
                            bestmove = move
                        score = max(score, abscore)
                        if score >= beta:
                            break
                        alpha = max(alpha, score)
                    else:
                        mborig.unmove()                
        else:
            move = legal_moves[0]
            mborig.move(move)
            score = ab_search(mborig, depth + 1, tt, alpha, beta)
            mborig.unmove()
            beta = min(beta, score)
            bestmove = move
            if score > alpha:
                for move in legal_moves[1:]:
                    mborig.move(move)
                    abscore = ab_search(mborig, depth + 1, tt, beta - 1, beta)
                    if abscore < score:
                        bestmove = move
                    score = min(score, abscore)
                    if score <= alpha:
                        mborig.unmove()
                        break
                    elif score < beta:
                        abscore = ab_search(mborig, depth + 1, tt, alpha, beta)
                        mborig.unmove()                        
                        if abscore < score:
                            bestmove = move
                        score = min(score, abscore)
                        if score <= alpha:
                            break
                        beta = min(beta, score)  
                    else:
                        mborig.unmove()                   
                    
        hashables = mborig.board.calc_same_hashables(bestmove)
        if score <= alphaorig:
            upper_bound = score
        elif score < betaorig:
            lower_bound = score
            upper_bound = score
        else:
            lower_bound = score
        for hashable, move in hashables.items():
            tt[hashable] = (lower_bound, upper_bound, move)
        return score
                
    min_score = float("-inf")
    max_score = float("inf")
    
    if tt is None:
        tt = {}
    score = ab_search(mb, depth=0, tt=tt, alpha=min_score, beta=max_score)
    dprint(debug, "count =", count)
    return score, count

def ai_pvs_iddfs(mb:Marubatsu, debug:bool=False, timelimit:float=10, eval_func=None,
                eval_params:dict={}, analyze:bool=False) -> tuple[int, int]|list:   
    """反復進化を利用した PVS で着手を選択する AI
    
    PVS の計算は ai_pvs_dls を利用して行う
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        debug:
            True の場合にデバッグ表示を行う
        timelimit:
            反復進化の制限時間を表す秒数
        eval_func:
            深さ制限探索で利用するミニマックス値を計算する性的評価関数
        eval_params:
            eval_func を呼び出す際に記述する実引数を表す dict
        analyze:
            True の場合に `analyze=True` を実引数に記述して ai_pvs_dls を呼び出す
        
    Returns:
        analyze が False の場合は計算した最善手
        analyze が True の場合は反復進化で計算を行った深さ制限探索の返り値を要素とした list
    """ 

    starttime = perf_counter()
    timelimit_pc = starttime + timelimit
    tt_for_mo = {}
    bestmove = mb.calc_legal_moves()[0]
    totalcount = 0
    resultlist = []
    for maxdepth in range(9 - mb.move_count):
        try:
            result = ai_pvs_dls(mb, maxdepth=maxdepth, timelimit_pc=timelimit_pc,
                                eval_func=eval_func, eval_params=eval_params,
                                analyze=True, tt_for_mo=tt_for_mo)
        except RuntimeError:
            dprint(debug, "time out")
            break
        tt_for_mo = result["tt"]
        totaltime = perf_counter() - starttime
        resultlist.append(result)
        candidate = result["candidate"]
        bestmove = result["bestmove"]
        count = result["count"]
        time = result["time"]
        totalcount += count
        dprint(debug, f"maxdepth: {maxdepth}, time: {time:6.2f}/{totaltime:6.2f} ms, count {count:5}/{totalcount:5}, bestmove: {bestmove}, candidate: {candidate}")
    dprint(debug, f"totaltime: {perf_counter() - starttime: 6.2f} ms")
    if analyze:
        return resultlist
    else:
        return bestmove
    
def ai_pmc(mb:Marubatsu, pnum:int=10000, timelimit:float|None=None, debug:bool=False, analyze:bool=False, *args, **kwargs):
    """原始モンテカルロ法で着手を選択する AI
    
    最善手は最高勝率で計算し、最高勝率が等しい場合は引き分け率で計算する
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        pnum:
            プレイアウトの回数
        timelimit:
            プレイアウトの制限時間表す秒数。None の場合は制限時間を設けない
        debug:
            True の場合にデバッグ表示を行う
        analyze:
            True の場合に返り値に分析用のデータを返す
        
    Returns:
        analyze が False の場合は計算した最善手
        analyze が True の場合は分析用のデータを返す
    """ 
       
    if mb.move_count == 8:
        best_move = mb.calc_legal_moves()[0]
        if analyze:
            return {
                "candidate": [mb.board.move_to_xy(best_move)],
                "ratio_by_move": {},
                "playout num": 0,
                "score_by_move": {best_move: 1},                
            }
        else:
            return best_move
    
    if timelimit is not None:   
        starttime = perf_counter()
        timelimit_pc = starttime + timelimit
    result = {}
    legal_moves = mb.calc_legal_moves()
    for move in legal_moves:
        result[move] = {
            mb.CIRCLE: 0,
            mb.CROSS: 0,
            mb.DRAW: 0,
        }
    playout_num = 0
    for _ in range(pnum):
        if timelimit is not None and perf_counter() > timelimit_pc:
            break
        for move in legal_moves:
            result[move][mb.playout(move)] += 1
        playout_num += 1

    best_moves = []
    best_movesxy = []
    best_ratio = (-1, 0)
    if analyze:
        ratio_by_move = {}
    for move, count in result.items():
        totalcount = max(1, playout_num)
        winratio = count[mb.turn] / totalcount
        drawratio = count[mb.DRAW] / totalcount
        movexy = mb.board.move_to_xy(move)
        dprint(debug, "=" * 50)
        dprint(debug, f"move {movexy}")
        dprint(debug, f"ratio      win: {winratio:.3f} draw {drawratio:.3f}")
        dprint(debug, f"best ratio win: {best_ratio[0]:.3f} draw {best_ratio[1]:.3f}", )
        if best_ratio is None or winratio > best_ratio[0] or (winratio == best_ratio[0] and drawratio > best_ratio[1]):
            best_ratio = (winratio, drawratio)
            best_moves = [move]
            best_movesxy = [movexy]
            dprint(debug, "UPDATE")
            dprint(debug, f"  best score {best_ratio}")
            dprint(debug, f"  best moves {best_movesxy}")
        elif winratio == best_ratio[0] and drawratio == best_ratio[1]:
            best_moves.append(move)
            best_movesxy.append(movexy)
            dprint(debug, "APPEND")
            dprint(debug, f"  best moves {best_movesxy}")
        if analyze:
            ratio_by_move[movexy] = (winratio, drawratio)
    if analyze:
        score_by_move = {mb.board.xy_to_move(x, y): round(winratio, 3) 
                         for (x, y), (winratio, drawratio) in ratio_by_move.items() }
        if mb.status == mb.PLAYING and max(score_by_move.values()) == 0:
            score_by_move = {mb.board.xy_to_move(x, y): round(drawratio, 3) 
                             for (x, y), (winratio, drawratio) in ratio_by_move.items() }         
        score_by_movexy = {
            mb.board.move_to_xy(move): score 
            for move, score in score_by_move.items()
        } 
        return {
            "candidate": best_movesxy,
            "ratio_by_move": ratio_by_move,
            "playout num": playout_num,
            "score_by_move": score_by_move,
            "score_by_movexy": score_by_movexy,
        }
    else:
        return choice(best_moves) 
    
def ai_pmc2(mb, pnum, timelimit=None, debug=False, analyze=False, *args, **kwargs):
    """原始モンテカルロ法で着手を選択する AI
    
    最善手は引き分けを 0.5 勝とした勝率で計算する
    
    Args:
        mb: 
            現在の局面を表す Marubatsu クラスのインスタンス
        pnum:
            プレイアウトの回数
        timelimit:
            プレイアウトの制限時間表す秒数。None の場合は制限時間を設けない
        debug:
            True の場合にデバッグ表示を行う
        analyze:
            True の場合に返り値に分析用のデータを返す
        
    Returns:
        analyze が False の場合は計算した最善手
        analyze が True の場合は分析用のデータを返す
    """ 
        
    if mb.move_count == 8:
        best_move = mb.calc_legal_moves()[0]
        if analyze:
            return {
                "candidate": [mb.board.move_to_xy(best_move)],
                "ratio_by_move": {},
                "playout num": 0,
                "score_by_move": {best_move: 1},                
            }
        else:
            return best_move
    
    if timelimit is not None:   
        starttime = perf_counter()
        timelimit_pc = starttime + timelimit
    legal_moves = mb.calc_legal_moves()
    score_by_move = defaultdict(float)

    playout_num = 0
    for _ in range(pnum):
        if timelimit is not None and perf_counter() > timelimit_pc:
            break
        for move in legal_moves:
            status = mb.playout(move)
            if status == mb.turn:
                score_by_move[move] += 1
            elif status == mb.DRAW:
                score_by_move[move] += 0.5
        playout_num += 1
    for move in legal_moves:
        score_by_move[move] /= max(1, playout_num)

    best_moves = []
    best_movesxy = []
    best_score = 0
    for move, score in score_by_move.items():
        movexy = mb.board.move_to_xy(move)
        dprint(debug, "=" * 50)
        dprint(debug, f"move {movexy}")
        dprint(debug, f"score:      {score:.3f}")
        dprint(debug, f"best score: {best_score:.3f}")
        if score > best_score:
            best_score = score
            best_moves = [move]
            best_movesxy = [movexy]
            dprint(debug, "UPDATE")
            dprint(debug, f"  best score {best_score}")
            dprint(debug, f"  best moves {best_movesxy}")
        elif score == best_score:
            best_moves.append(move)
            best_movesxy.append(movexy)
            dprint(debug, "APPEND")
            dprint(debug, f"  best moves {best_movesxy}")
    if analyze:
        score_by_movexy = {
            mb.board.move_to_xy(move): score 
            for move, score in score_by_move.items()
        }
        return {
            "candidate": best_movesxy,
            "playout num": playout_num,
            "score_by_move": score_by_movexy
        }
    else:
        return choice(best_moves) 
    
class MAB:
    """多腕バンディット問題を扱うクラス.
    
    Attributes:
        p (list[float]):
            各スロットマシンでコインが当たる確率を表す list
        num (int):
            スロットマシンの台数
    """    
    
    def __init__(self, p:list[int]):
        """ イニシャライザ 

        Args:
            p: 各スロットマシンでコインが当たる確率を表す list
        """
        
        self.num = len(p)
        self.p = p

    def play(self, arm:int) -> int:
        """ スロットマシンのレバーを引く.

        Args:
            arm: レバーを引くスロットマシンの番号

        Returns:
            得られたコインの枚数
        """
        
        return int(np.random.rand() < self.p[arm])  
    
class MAB_Agent(metaclass=ABCMeta):
    """多腕バンディット問題のエージェントを実装するための基底クラス

    クラスの詳細については下記のリンク先を参照
    https://qiita.com/ysgeso/items/4675825b2d728a1850d0#%E5%9F%BA%E5%BA%95%E3%82%AF%E3%83%A9%E3%82%B9mab_agent%E3%81%AE%E5%AE%9A%E7%BE%A9
    """

    def __init__(self, p):
        self.mab = MAB(p=p)
        self.title = self.NAME
        
    def save(self, fname):
        with gzip.open(f"{fname}.pkl", "wb") as f:
            pickle.dump(self, f)
            print("save completed.")        
        
    @staticmethod
    def load(fname):
        with gzip.open(f"{fname}.pkl", "rb") as f:
            return pickle.load(f)   

    def play_episode(self, stepnum):
        self.stepnum = stepnum
        self.total_coin = 0
        self.total_coins = []
        self.mean_coin = 0
        self.mean_coins = []
        self.slot = {
            "total_coin": [0] * self.mab.num,
            "mean_coin": [0] * self.mab.num,
            "selectnum": [0] * self.mab.num,
            "total_coins": [[] for _ in range(self.mab.num)],
            "mean_coins": [[] for _ in range(self.mab.num)],
            "selectnums": [[] for _ in range(self.mab.num)],
        }

        for self.step in range(self.stepnum):
            selectarm = self.select_arm()
            coin = self.mab.play(selectarm)
            self.total_coin += coin
            self.total_coins.append(self.total_coin)
            self.mean_coin = self.total_coin / (self.step + 1)
            self.mean_coins.append(self.mean_coin)
            self.slot["total_coin"][selectarm] += coin
            self.slot["selectnum"][selectarm] += 1
            self.slot["mean_coin"][selectarm] = self.slot["total_coin"][selectarm] / self.slot["selectnum"][selectarm]
            for arm in range(self.mab.num):
                self.slot["total_coins"][arm].append(self.slot["total_coin"][arm])
                self.slot["mean_coins"][arm].append(self.slot["mean_coin"][arm])
                self.slot["selectnums"][arm].append(self.slot["selectnum"][arm])
            
    @abstractmethod    
    def select_arm(self):
        pass  
    
    def play_episodes(self, stepnum, episodenum):
        self.stepnum = stepnum
        self.episodenum = episodenum
        self.mean_coins_by_step = np.zeros((self.episodenum, self.stepnum), dtype="float16")
        self.slotratio_by_step = np.zeros((self.mab.num, self.episodenum, self.stepnum), dtype="float16")

        for episode in tqdm(range(self.episodenum)):  
            self.play_episode(self.stepnum)
            self.mean_coins_by_step[episode, :] = self.mean_coins
            for arm in range(self.mab.num):
                self.slotratio_by_step[arm, episode, :] = self.slot["mean_coins"][arm]            
    
        self.mean_mean_coins_by_step = np.mean(self.mean_coins_by_step, axis=0)
        self.std_mean_coins_by_step = np.std(self.mean_coins_by_step, axis=0, dtype="float64")
        self.mean_estimate_coins_by_step = np.mean(self.slotratio_by_step , axis=1) 
        self.std_estimate_coins_by_step = np.std(self.slotratio_by_step , axis=1, dtype="float64")    
        
    def print_summary(self):
        print(f"{self.title} の結果のまとめ")
        if hasattr(self, "stepnum"):
            print("============================")
            print(f"総ステップ数 = {self.stepnum}")
            print("最後に行われたエピソードの結果")
            print(f"得られたコインの総数　 = {self.total_coin:5d}")
            print(f"得られたコインの平均　 = {self.mean_coin:.3f}")
            for arm in range(self.mab.num):
                print(f"スロットマシン {arm} (p={self.mab.p[arm]:.2f})")
                print(f"  得られたコインの総数 = {self.slot["total_coin"][arm]:5d}")
                print(f"  レバーを引いた回数　 = {self.slot["selectnum"][arm]:5d}")
                print(f"  得られたコインの平均 = {self.slot["mean_coin"][arm]:.3f}")            
        if hasattr(self, "episodenum"):
            print("============================")
            print(f"{self.episodenum} エピソードの結果")
            print(f"最終ステップのステップ当たりのコインの平均　　 = {self.mean_mean_coins_by_step[-1]:.3f}")            
            print(f"最終ステップのステップ当たりのコインの標準偏差 = {self.std_mean_coins_by_step[-1]:.3f}")
            for arm in range(self.mab.num):
                print(f"スロットマシン {arm} (p={self.mab.p[arm]:.2f})")
                print(f"  最終ステップの当たりの確率の推測値の平均　　 = {self.mean_estimate_coins_by_step[arm][-1]:.3f}")
                print(f"  最終ステップの当たりの確率の推測値の標準偏差 = {self.std_estimate_coins_by_step[arm][-1]:.5f}")
        print()
                
    def draw_cumulative_reward(self, miny=None, maxy=None):
        plt.title(f"{self.title}\n累積報酬")
        maxp = max(self.mab.p)
        upperbounds = [step * maxp for step in range(self.stepnum)]
        plt.plot(upperbounds, label="上限", c="k")
        plt.plot(self.total_coins, label="コインの総数")
        for arm in range(self.mab.num):
            plt.plot(self.slot["total_coins"][arm], linestyle="--",
                     label=f"arm {arm} (p={self.mab.p[arm]:.2f})")
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("コインの枚数")
        plt.legend()
        plt.show() 

    def draw_cumulative_reward_per_step(self, miny=0, maxy=1):
        plt.title(f"{self.title}\nステップ当たりの累積報酬")
        maxp = max(self.mab.p)
        upperbounds = [maxp for step in range(self.stepnum)]
        plt.plot(upperbounds, label="上限", c="k")        
        mean = np.mean(self.mab.p)
        means = [mean for step in range(self.stepnum)]
        plt.plot(means, label="当たりの平均")
        plt.plot(self.mean_coins, label="ステップ当たりのコインの枚数")
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりのコインの枚数")
        plt.legend()
        plt.show() 
        
    def draw_selectnum(self, miny=None, maxy=None):
        plt.title(f"{self.title}\nスロットマシンの選択回数")
        for arm in range(self.mab.num):
            plt.plot(self.slot["selectnums"][arm], label=f"arm {arm} (p={self.mab.p[arm]:.2f})")
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("選択回数")
        plt.legend()
        plt.show()

    def draw_estimated_odds_of_arm(self, miny=0, maxy=1):
        plt.title(f"{self.title}\nスロットマシンの当たりの確率の推定値")
        for arm in range(self.mab.num):
            plt.plot([self.mab.p[arm] for _ in range(self.stepnum)], linestyle=":", c="k")
            plt.plot(self.slot["mean_coins"][arm], label=f"arm {arm} (p={self.mab.p[arm]:.2f})")
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("当たりの確率")
        plt.legend()
        plt.show()
        
    def draw_cumulative_rewards(self, episodenum=10, miny=None, maxy=None):
        plt.title(f"{self.title}\n{episodenum} エピソードのステップ当たりの累積報酬")        
        for episode in range(episodenum):  
            plt.plot(self.mean_coins_by_step[episode, :])
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりのコインの枚数")
        plt.show()
        
    def draw_mean_cumulative_reward_by_step(self, miny=None, maxy=None):
        plt.title(f"{self.title}\nステップ当たりの累積報酬の平均（{self.episodenum} エピソード）")
        plt.plot(self.mean_mean_coins_by_step)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりの累積報酬の平均")
        plt.show()
        
    @staticmethod
    def compare_mean_cumulative_reward_by_step(agent_list, miny=0, maxy=1):
        plt.title(f"ステップ当たりの累積報酬の平均の比較（{agent_list[0].episodenum} エピソード）")
        maxp = max(agent_list[0].mab.p)
        upperbounds = [maxp for step in range(agent_list[0].stepnum)]
        plt.plot(upperbounds, label="上限", c="k")
        for agent in agent_list:
            plt.plot(agent.mean_mean_coins_by_step, label=agent.title)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりの累積報酬の平均")
        plt.legend()
        plt.show() 
        
    def draw_std_cumulative_reward_by_step(self, miny=0, maxy=1):
        plt.title(f"{self.title}\nステップ当たりの累積報酬の標準偏差（{self.episodenum} エピソード）")
        plt.plot(self.std_mean_coins_by_step)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりの累積報酬の標準偏差")
        plt.show()
        
    @staticmethod
    def compare_std_cumulative_reward_by_step(agent_list, miny=0, maxy=1):
        plt.title(f"ステップ当たりの累積報酬の標準偏差の比較（{agent_list[0].episodenum} エピソード）")
        for agent in agent_list:
            plt.plot(agent.std_mean_coins_by_step, label=agent.title)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりの累積報酬の標準偏差")
        plt.legend()
        plt.show()  
        
    def draw_histogram_of_cumulative_reward_by_step(self, steplist=None, stepmul=10):
        if steplist is None:
            steplist = []
            step = 1
            while step < self.stepnum:
                steplist.append(step - 1)
                step *= stepmul
            steplist.append(self.stepnum - 1)
        for step in steplist:
            plt.title(f"{self.title}\n{step} ステップでのステップ当たりの累積報酬（{self.episodenum} エピソード）")
            plt.hist(self.mean_coins_by_step[:, step], bins=20)
            plt.xlabel("ステップ当たりの累積報酬")
            plt.ylabel("回数")
            plt.show()      
            
    def draw_ci_of_cumulative_reward_by_step(self, sigmul=3, miny=0, maxy=1):
        plt.title(f"{self.title}\nステップ当たりの累積報酬の平均 ± {sigmul}σ の範囲（{self.episodenum} エピソード）")
        plt.plot(self.mean_mean_coins_by_step)
        mean_minus_sigma = self.mean_mean_coins_by_step - sigmul * self.std_mean_coins_by_step
        mean_plus_sigma = self.mean_mean_coins_by_step + sigmul * self.std_mean_coins_by_step
        plt.fill_between(np.arange(self.stepnum), mean_minus_sigma, mean_plus_sigma, alpha=0.5)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("ステップ当たりの累積報酬の平均")
        plt.show() 

    def draw_ci_of_estimated_odds_of_arm(self, sigmul=3, miny=0, maxy=1):        
        plt.title(f"{self.title}\nスロットマシンの当たりの確率の推測値の平均 ± {sigmul}σ の範囲（{self.episodenum} エピソード）")
        for arm in range(self.mab.num):
            plt.plot(self.mean_estimate_coins_by_step[arm], label=f"arm {arm} (p={self.mab.p[arm]:.2f})")
            mean_minus_sigma = self.mean_estimate_coins_by_step[arm] - sigmul * self.std_estimate_coins_by_step[arm]
            mean_plus_sigma = self.mean_estimate_coins_by_step[arm] + sigmul * self.std_estimate_coins_by_step[arm]
            plt.fill_between(np.arange(self.stepnum), mean_minus_sigma, mean_plus_sigma, alpha=0.5)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("当たりの確率")
        plt.legend()
        plt.show()
        
    def draw_std_estimated_odds_of_arm(self, miny=0, maxy=1):        
        plt.title(f"{self.title}\nスロットマシンの当たりの確率の推測値の標準偏差（{self.episodenum} エピソード）")
        for arm in range(self.mab.num):
            plt.plot(self.std_estimate_coins_by_step[arm], label=f"arm {arm} (p={self.mab.p[arm]:.2f})")
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("標準偏差")
        plt.legend()
        plt.show()  

    @staticmethod
    def compare_mean_cumulative_reward_by_hparam(agent_list, hpname, steplist, miny=None, maxy=None):
        plt.title(f"{agent_list[0].NAME}\nステップ当たりの累積報酬の平均の比較（{agent_list[0].episodenum} エピソード）")
        for step in steplist:
            X = []
            Y = []
            for agent in sorted(agent_list, key=lambda agent: getattr(agent, hpname)):
                X.append(getattr(agent, hpname))
                Y.append(agent.mean_mean_coins_by_step[step])
            plt.plot(X, Y, label=f"ステップ数={step}")
        plt.xlabel(hpname)    
        plt.ylabel("ステップ当たりの累積報酬の平均")
        plt.ylim(miny, maxy)    
        plt.legend()
        plt.show()

    @staticmethod
    def draw_best_hparam_by_step(agent_list, hpname, miny=0, maxy=None):
        plt.title(f"{agent_list[0].NAME}\n最適なハイパーパラメータの推移（{agent_list[0].episodenum} エピソード）")
        mean_mean_coins_by_step_list = [ agent.mean_mean_coins_by_step for agent in agent_list]
        best_index = np.argmax(mean_mean_coins_by_step_list, axis=0)
        best_hparams = [getattr(agent_list[index], hpname) for index in best_index ]
        plt.plot(best_hparams)
        plt.xlabel("ステップ数")    
        plt.ylabel(hpname)
        plt.ylim(miny, maxy)    
        plt.show()   
        
    def calc_accuracy_by_step(self):
        bestarm = np.argmax(self.mab.p)
        max_ratio = np.max(self.slotratio_by_step, axis=0)
        best_estimated_arm = self.slotratio_by_step == max_ratio
        best_estimated_armnum = np.sum(best_estimated_arm, axis=0)
        best_estimated_armnum_is_one = (best_estimated_armnum == 1)
        is_correct = (best_estimated_arm[bestarm] & best_estimated_armnum_is_one)
        self.accuracy_by_step = np.sum(is_correct, axis=0) / self.episodenum

    def draw_accuracy_by_step(self, miny=0, maxy=1):
        self.calc_accuracy_by_step()
        plt.title(f"{self.title}\n判定精度の推移（{self.episodenum} エピソード）")
        plt.plot(self.accuracy_by_step)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("判定精度")
        plt.show()     
        
    @staticmethod
    def compare_accuracy_by_step(agent_list, miny=0, maxy=1):
        plt.title(f"判定精度の推移の比較（{agent_list[0].episodenum} エピソード）")
        for agent in agent_list:
            agent.calc_accuracy_by_step()
            plt.plot(agent.accuracy_by_step, label=agent.title)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("判定精度")
        plt.legend()
        plt.show() 
                
    @staticmethod
    def draw_accuracy_of_best_agent_by_step(agent_list, miny=0, maxy=None):
        mean_mean_coins_by_step_list = [agent.mean_mean_coins_by_step for agent in agent_list]
        best_index = np.argmax(mean_mean_coins_by_step_list, axis=0)
        for agent in agent_list:
            agent.calc_accuracy_by_step()
        accuracy_of_best_hparam_by_step = []
        for step, index in enumerate(best_index):
            accuracy_of_best_hparam_by_step.append(agent_list[index].accuracy_by_step[step])
            
        plt.title(f"{agent_list[0].NAME}\n最適なエージェントにおける判定精度の推移（{agent_list[0].episodenum} エピソード）")
        plt.plot(accuracy_of_best_hparam_by_step)
        plt.ylim(miny, maxy)
        plt.xlabel("ステップ数")
        plt.ylabel("判定精度")
        plt.show() 
        return accuracy_of_best_hparam_by_step        
        
class Random_MAB_Agent(MAB_Agent):
    NAME = "完全ランダム（原始モンテカルロ法の近似）"
    
    def select_arm(self):
        return np.random.choice(self.mab.num)
    
class Greedy_MAB_Agent(MAB_Agent):
    NAME = "貪欲法"
    
    def select_arm(self):
        maxcoin = max(self.slot["mean_coin"])
        bestarms = []
        for arm in range(self.mab.num):
            if maxcoin == self.slot["mean_coin"][arm]:
                bestarms.append(arm)           
        return np.random.choice(bestarms)
    
class Epsilon_Greedy_MAB_Agent(MAB_Agent):
    NAME = "ε-greedy 法"

    def __init__(self, p, epsilon):
        self.mab = MAB(p=p)
        self.epsilon = epsilon
        self.title = f"{self.NAME}(ε={epsilon})"
        
    def select_arm(self):
        if np.random.uniform() < self.epsilon:
            return np.random.choice(self.mab.num)
        else:
            maxcoin = max(self.slot["mean_coin"])
            bestarms = []
            for arm in range(self.mab.num):
                if maxcoin == self.slot["mean_coin"][arm]:
                    bestarms.append(arm)           
            return np.random.choice(bestarms)
        
class Epsilon_Greedy_MAB_Agent(MAB_Agent):
    NAME = "ε-greedy 法"

    def __init__(self, p, epsilon):
        self.mab = MAB(p=p)
        self.epsilon = epsilon
        self.title = f"{self.NAME}(ε={epsilon})"
        
    def select_arm(self):
        if np.random.uniform() < self.epsilon:
            return np.random.choice(self.mab.num)
        else:
            maxcoin = max(self.slot["mean_coin"])
            bestarms = []
            for arm in range(self.mab.num):
                if maxcoin == self.slot["mean_coin"][arm]:
                    bestarms.append(arm)           
            return np.random.choice(bestarms)
